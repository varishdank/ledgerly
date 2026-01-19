const formatterCache = new Map<string, Intl.NumberFormat>();

export function currencyFractionDigits(currency: string): number {
  try {
    return (
      new Intl.NumberFormat(undefined, {
        style: 'currency',
        currency,
      }).resolvedOptions().maximumFractionDigits ?? 2
    );
  } catch {
    return 2;
  }
}

function formatter(currency: string): Intl.NumberFormat {
  let instance = formatterCache.get(currency);
  if (!instance) {
    instance = new Intl.NumberFormat(undefined, {
      style: 'currency',
      currency,
      currencyDisplay: 'narrowSymbol',
      maximumFractionDigits: currencyFractionDigits(currency),
    });
    formatterCache.set(currency, instance);
  }
  return instance;
}

export function formatMoney(minor: number, currency: string): string {
  const digits = currencyFractionDigits(currency);
  return formatter(currency).format(minor / 10 ** digits);
}

/** Compact form for axis labels and dense rows: $4.8k, $1.2M. */
export function formatMoneyCompact(minor: number, currency: string): string {
  const digits = currencyFractionDigits(currency);
  const major = minor / 10 ** digits;
  const abs = Math.abs(major);
  const symbol =
    formatter(currency)
      .formatToParts(0)
      .find((part) => part.type === 'currency')?.value ?? '';
  if (abs >= 1_000_000) {
    return `${symbol}${(major / 1_000_000).toFixed(1)}M`;
  }
  if (abs >= 1_000) {
    return `${symbol}${(major / 1_000).toFixed(1)}k`;
  }
  return formatter(currency).format(major);
}

export function minorFromInput(value: string | number, currency: string): number | null {
  const normalized = String(value)
    .replace(/,/g, '')
    .replace(/[^\d.-]/g, '')
    .trim();
  if (!normalized) {
    return null;
  }
  const parsed = Number(normalized);
  if (!Number.isFinite(parsed)) {
    return null;
  }
  return Math.round(parsed * 10 ** currencyFractionDigits(currency));
}

export function majorFromMinor(minor: number, currency: string): string {
  const digits = currencyFractionDigits(currency);
  return (minor / 10 ** digits).toFixed(digits);
}

export function formatPercent(value: number | null, digits = 1): string {
  if (value === null || !Number.isFinite(value)) {
    return '—';
  }
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatDelta(value: number | null): string {
  if (value === null || !Number.isFinite(value)) {
    return 'No prior data';
  }
  const sign = value > 0 ? '+' : '';
  return `${sign}${(value * 100).toFixed(1)}%`;
}

export function formatMonth(month: string): string {
  const [year, monthNumber] = month.split('-').map(Number);
  if (!year || !monthNumber) {
    return month;
  }
  return new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' }).format(
    new Date(year, monthNumber - 1, 1),
  );
}

export function formatShortMonth(month: string): string {
  const [year, monthNumber] = month.split('-').map(Number);
  if (!year || !monthNumber) {
    return month;
  }
  return new Intl.DateTimeFormat(undefined, { month: 'short' }).format(
    new Date(year, monthNumber - 1, 1),
  );
}

export function formatDate(value: string): string {
  const [year, month, day] = value.split('-').map(Number);
  if (!year || !month || !day) {
    return value;
  }
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date(year, month - 1, day));
}

export function formatDayLabel(value: string): string {
  const [year, month, day] = value.split('-').map(Number);
  if (!year || !month || !day) {
    return value;
  }
  return new Intl.DateTimeFormat(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  }).format(new Date(year, month - 1, day));
}

export function todayIso(): string {
  const now = new Date();
  const month = `${now.getMonth() + 1}`.padStart(2, '0');
  const day = `${now.getDate()}`.padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

/**
 * The user's "today", not the browser's. The API validates future dates against
 * the profile timezone, so a UTC laptop near midnight would otherwise be rejected.
 */
export function todayIsoIn(timezone?: string | null): string {
  if (!timezone) {
    return todayIso();
  }
  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: timezone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).formatToParts(new Date());
    const part = (type: Intl.DateTimeFormatPartTypes) =>
      parts.find((entry) => entry.type === type)?.value;
    const year = part('year');
    const month = part('month');
    const day = part('day');
    if (year && month && day) {
      return `${year}-${month}-${day}`;
    }
  } catch {
    // Unknown timezone: fall back to the browser clock.
  }
  return todayIso();
}

export function currentMonthKey(): string {
  return todayIso().slice(0, 7);
}

export function currentMonthKeyIn(timezone?: string | null): string {
  return todayIsoIn(timezone).slice(0, 7);
}

export function shiftMonth(month: string, delta: number): string {
  const [year, monthNumber] = month.split('-').map(Number);
  const total = year * 12 + (monthNumber - 1) + delta;
  const nextYear = Math.floor(total / 12);
  const nextMonth = (total % 12) + 1;
  return `${nextYear}-${`${nextMonth}`.padStart(2, '0')}`;
}

export function monthStart(month: string): string {
  return `${month}-01`;
}

export function monthEndExclusive(month: string): string {
  return `${shiftMonth(month, 1)}-01`;
}
