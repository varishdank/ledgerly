from __future__ import annotations

import codecs
import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID

from app.core.errors import Unprocessable
from app.schemas.imports import DateFormat, SuggestedMapping

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20_000
PREVIEW_ROWS = 20
SUPPORTED_ENCODINGS = {"utf-8", "utf-8-sig", "utf-16", "windows-1252", "cp1252"}
SUPPORTED_DELIMITERS = {",", ";", "\t"}
DATE_FORMATS: dict[str, str] = {
    "MM/DD/YYYY": "%m/%d/%Y",
    "DD/MM/YYYY": "%d/%m/%Y",
    "YYYY-MM-DD": "%Y-%m-%d",
    "MM/DD/YY": "%m/%d/%y",
    "YYYY/MM/DD": "%Y/%m/%d",
    "DD.MM.YYYY": "%d.%m.%Y",
}


@dataclass(slots=True)
class DetectedFile:
    encoding: str
    delimiter: str
    has_header: bool
    columns: list[str]


@dataclass(slots=True)
class ParsedRow:
    row_number: int
    raw: dict[str, str]


def _unreadable(message: str) -> Unprocessable:
    return Unprocessable(
        message,
        details=[{"field": "file", "code": "unreadable", "message": message}],
    )


def decode_file(data: bytes, encoding: str | None) -> tuple[str, str]:
    if encoding:
        normalized = encoding.lower()
        if normalized not in SUPPORTED_ENCODINGS:
            raise Unprocessable(
                "Unsupported encoding.",
                details=[
                    {
                        "field": "encoding",
                        "code": "unsupported",
                        "message": "Use utf-8, utf-16, or windows-1252.",
                    }
                ],
            )
        try:
            label = "utf-16" if normalized.startswith("utf-16") else normalized
            return data.decode(normalized), label
        except UnicodeDecodeError as exc:
            raise _unreadable("The file could not be decoded with that encoding.") from exc

    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            return data.decode("utf-16"), "utf-16"
        except UnicodeDecodeError as exc:
            raise _unreadable("The UTF-16 file could not be decoded.") from exc

    try:
        text = data.decode("utf-8-sig")
        return text, "utf-8"
    except UnicodeDecodeError:
        try:
            return data.decode("cp1252"), "windows-1252"
        except UnicodeDecodeError as exc:
            raise _unreadable("The file is not valid UTF-8 or Windows-1252 text.") from exc


def detect_delimiter(text: str) -> str:
    # Sniffer first; if it can't make up its mind (tiny files, quoted commas
    # everywhere) fall back to counting candidates on the first line.
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        if dialect.delimiter in SUPPORTED_DELIMITERS:
            return dialect.delimiter
    except csv.Error:
        pass

    first_line = sample.splitlines()[0] if sample.splitlines() else ""
    counts = {delimiter: first_line.count(delimiter) for delimiter in SUPPORTED_DELIMITERS}
    best = max(counts.values())
    if best == 0:
        raise Unprocessable(
            "Could not detect a CSV delimiter.",
            details=[
                {
                    "field": "file",
                    "code": "delimiter",
                    "message": "Use commas, semicolons, or tabs.",
                }
            ],
        )
    for delimiter, count in counts.items():
        if count == best:
            return delimiter
    return ","


def _unique_columns(header: list[str]) -> list[str]:
    columns: list[str] = []
    seen: set[str] = set()
    for index, raw in enumerate(header):
        base = raw.strip() or f"Column {index + 1}"
        candidate = base
        suffix = 2
        while candidate.lower() in seen:
            candidate = f"{base} ({suffix})"
            suffix += 1
        seen.add(candidate.lower())
        columns.append(candidate)
    return columns


def parse_csv(
    data: bytes,
    *,
    encoding: str | None = None,
    delimiter: str | None = None,
) -> tuple[DetectedFile, list[ParsedRow]]:
    if len(data) > MAX_FILE_BYTES:
        raise Unprocessable(
            "The file is larger than 5 MB.",
            details=[{"field": "file", "code": "too_large", "message": "Upload a smaller file."}],
        )
    if delimiter is not None and delimiter not in SUPPORTED_DELIMITERS:
        raise Unprocessable(
            "Unsupported delimiter.",
            details=[
                {
                    "field": "delimiter",
                    "code": "unsupported",
                    "message": "Use a comma, semicolon, or tab.",
                }
            ],
        )

    text, detected_encoding = decode_file(data, encoding)
    detected_delimiter = delimiter or detect_delimiter(text)
    sample = text[:8192]
    try:
        has_header = csv.Sniffer().has_header(sample)
    except csv.Error:
        has_header = True

    reader = csv.reader(io.StringIO(text), delimiter=detected_delimiter)
    try:
        rows = list(reader)
    except csv.Error as exc:
        raise _unreadable("The CSV could not be parsed.") from exc

    if not rows:
        raise _unreadable("The file is empty.")
    width = max(len(row) for row in rows)
    if width < 2:
        raise Unprocessable(
            "The file needs at least two columns.",
            details=[
                {
                    "field": "file",
                    "code": "columns",
                    "message": "Export a CSV with at least two columns.",
                }
            ],
        )

    if has_header:
        columns = _unique_columns(rows[0])
        data_rows = rows[1:]
        start_index = 1
    else:
        columns = _unique_columns([f"Column {index + 1}" for index in range(width)])
        data_rows = rows
        start_index = 0

    parsed: list[ParsedRow] = []
    for offset, row in enumerate(data_rows):
        row_number = offset + 1
        padded = list(row) + [""] * (len(columns) - len(row))
        values = {column: padded[index].strip() for index, column in enumerate(columns)}
        if not any(value for value in values.values()):
            continue
        parsed.append(ParsedRow(row_number=row_number, raw=values))

    if not parsed:
        raise _unreadable("The file has a header but no data rows.")
    if len(parsed) > MAX_ROWS:
        raise Unprocessable(
            f"The file has more than {MAX_ROWS:,} rows.",
            details=[
                {
                    "field": "file",
                    "code": "row_limit",
                    "message": "Split the file or narrow the date range.",
                }
            ],
        )

    _ = start_index
    return (
        DetectedFile(
            encoding=detected_encoding,
            delimiter=detected_delimiter,
            has_header=has_header,
            columns=columns,
        ),
        parsed,
    )


def parse_date_value(value: str, date_format: DateFormat) -> date | None:
    text = value.strip().split("T")[0].split(" ")[0]
    if not text:
        return None
    try:
        return datetime.strptime(text, DATE_FORMATS[date_format]).date()
    except ValueError:
        return None


def parse_amount_value(value: str, decimal_separator: str) -> int | None:
    # Banks disagree on how to write negatives: (12.34), 12.34- and -12.34
    # all show up in the wild, so handle the bracketed/trailing forms here.
    text = value.strip()
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    trailing_minus = text.endswith("-") and not text.startswith("-")
    if trailing_minus:
        text = text[:-1]
        negative = True

    cleaned = re.sub(r"[^\d,.\-+]", "", text)
    if not cleaned or cleaned in {"-", "+", ".", ","}:
        return None
    if decimal_separator == ",":
        cleaned = cleaned.replace(".", "").replace(",", ".")
    else:
        cleaned = cleaned.replace(",", "")
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        return None
    if negative:
        amount = -amount
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def normalize_description(value: str) -> str:
    # Fingerprints have to survive cosmetic differences between exports of
    # the same statement, so collapse case/whitespace/prefix noise away.
    text = value.strip().strip("\"'").lstrip("*#").strip()
    return " ".join(text.lower().split())


def fingerprint_for(
    account_id: UUID, transaction_date: date, amount_minor: int, description: str
) -> str:
    payload = (
        f"{account_id}|{transaction_date.isoformat()}|{amount_minor}|"
        f"{normalize_description(description)}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _find_column(columns: list[str], names: tuple[str, ...]) -> str | None:
    lowered = {column.lower().strip(): column for column in columns}
    for name in names:
        if name in lowered:
            return lowered[name]
    for column in columns:
        low = column.lower().strip()
        if any(name in low for name in names):
            return column
    return None


def _detect_date_format(values: list[str]) -> DateFormat:
    for value in values:
        text = value.strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}", text):
            return "YYYY-MM-DD"
        if re.match(r"^\d{4}/\d{1,2}/\d{1,2}", text):
            return "YYYY/MM/DD"
        if re.match(r"^\d{1,2}\.\d{1,2}\.\d{4}", text):
            return "DD.MM.YYYY"
        if re.match(r"^\d{1,2}/\d{1,2}/\d{2}$", text):
            return "MM/DD/YY"
    # Ambiguous slash dates (d/m/Y vs m/d/Y): disambiguate from the sampled
    # components — a component above 12 can only be a day. (Monzo exports
    # DD/MM/YYYY; US banks do the opposite. Guessing wrong silently
    # invalidates every row with a day over 12.)
    slash_dates = [
        match
        for value in values
        if (match := re.match(r"^(\d{1,2})/(\d{1,2})/\d{4}", value.strip()))
    ]
    if slash_dates:
        if any(int(match.group(1)) > 12 for match in slash_dates):
            return "DD/MM/YYYY"
        if any(int(match.group(2)) > 12 for match in slash_dates):
            return "MM/DD/YYYY"
    return "MM/DD/YYYY"


def _detect_decimal_separator(values: list[str]) -> str:
    if any(re.search(r",\d{1,2}$", value.strip()) for value in values) and not any(
        "." in value for value in values
    ):
        return ","
    return "."


def suggest_mapping(detected: DetectedFile, rows: list[ParsedRow]) -> SuggestedMapping:
    columns = detected.columns
    date_column = _find_column(
        columns, ("transaction date", "posted date", "posting date", "date", "value date")
    )
    description_column = _find_column(
        columns, ("description", "memo", "payee", "details", "narrative", "name")
    )
    amount_column = _find_column(columns, ("transaction amount", "amount", "value"))
    debit_column = _find_column(columns, ("debit", "withdrawal", "withdrawals", "charge"))
    credit_column = _find_column(columns, ("credit", "deposit", "deposits"))
    category_column = _find_column(columns, ("category", "categories"))

    sample = rows[:20]
    date_values = [row.raw.get(date_column, "") for row in sample] if date_column else []
    amount_values = [row.raw.get(amount_column, "") for row in sample] if amount_column else []
    if not amount_values:
        amount_values = [
            row.raw.get(debit_column or "", "") or row.raw.get(credit_column or "", "")
            for row in sample
        ]

    if debit_column and credit_column:
        amount_column = None
        sign_convention = "debit_credit"
    else:
        debit_column = None
        credit_column = None
        sign_convention = "signed"
        if amount_column and all(
            not value.strip() or not value.strip().startswith(("-", "+")) for value in amount_values
        ):
            sign_convention = "negative_is_expense"

    return SuggestedMapping(
        date=date_column,
        description=description_column,
        amount=amount_column,
        debit=debit_column,
        credit=credit_column,
        category=category_column,
        date_format=_detect_date_format(date_values),
        decimal_separator=_detect_decimal_separator(amount_values),
        sign_convention=sign_convention,
    )


def is_supported_extension(filename: str) -> bool:
    return Path(filename).suffix.lower() in {".csv", ".txt"}


__all__ = [
    "MAX_FILE_BYTES",
    "MAX_ROWS",
    "PREVIEW_ROWS",
    "DetectedFile",
    "ParsedRow",
    "decode_file",
    "detect_delimiter",
    "fingerprint_for",
    "is_supported_extension",
    "normalize_description",
    "parse_amount_value",
    "parse_csv",
    "parse_date_value",
    "suggest_mapping",
]
