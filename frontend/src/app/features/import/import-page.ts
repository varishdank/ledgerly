import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { ApiError } from '../../core/api-error';
import { AuthStore } from '../../core/auth/auth-store';
import { FinanceApi } from '../../core/finance-api';
import { formatDate, formatMoney } from '../../core/money';
import {
  Account,
  Category,
  ImportBatch,
  ImportBatchSummary,
  ImportCommitResponse,
  ImportDateFormat,
  ImportDetail,
  ImportMappingPayload,
  ImportRowPreview,
  ImportRowStatus,
  ImportSignConvention,
} from '../../core/models';
import { ToastService } from '../../core/toast.service';

const DATE_FORMATS: ImportDateFormat[] = [
  'MM/DD/YYYY',
  'DD/MM/YYYY',
  'YYYY-MM-DD',
  'MM/DD/YY',
  'YYYY/MM/DD',
  'DD.MM.YYYY',
];

@Component({
  selector: 'app-import-page',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './import-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ImportPage {
  private readonly api = inject(FinanceApi);
  private readonly auth = inject(AuthStore);
  private readonly toast = inject(ToastService);
  private readonly fb = inject(FormBuilder);

  protected readonly dateFormats = DATE_FORMATS;

  protected readonly accounts = signal<Account[]>([]);
  protected readonly categories = signal<Category[]>([]);
  protected readonly history = signal<ImportBatchSummary[]>([]);
  protected readonly historyLoading = signal(true);
  protected readonly historyError = signal<string | null>(null);

  protected readonly step = signal<1 | 2 | 3 | 4>(1);
  protected readonly file = signal<File | null>(null);
  protected readonly batch = signal<ImportBatch | null>(null);
  protected readonly uploading = signal(false);
  protected readonly uploadError = signal<string | null>(null);

  protected readonly mappingSaving = signal(false);
  protected readonly mappingError = signal<string | null>(null);
  protected readonly committing = signal(false);
  protected readonly commitResult = signal<ImportCommitResponse | null>(null);
  protected readonly undoing = signal<string | null>(null);

  protected readonly currency = computed(() => this.auth.user()?.base_currency ?? 'USD');
  protected readonly activeAccounts = computed(() =>
    this.accounts().filter((account) => !account.is_archived),
  );
  protected readonly hasAccounts = computed(() => this.activeAccounts().length > 0);
  protected readonly columns = computed(() => this.batch()?.detected.columns ?? []);
  protected readonly preview = computed(() => this.batch()?.preview ?? []);

  protected readonly uploadForm = this.fb.nonNullable.group({
    account_id: this.fb.nonNullable.control('', Validators.required),
    encoding: this.fb.nonNullable.control(''),
    delimiter: this.fb.nonNullable.control(''),
  });

  protected readonly mappingForm = this.fb.nonNullable.group({
    mode: this.fb.nonNullable.control<'amount' | 'debit_credit'>('amount'),
    date: this.fb.nonNullable.control('', Validators.required),
    description: this.fb.nonNullable.control('', Validators.required),
    amount: this.fb.nonNullable.control(''),
    debit: this.fb.nonNullable.control(''),
    credit: this.fb.nonNullable.control(''),
    category: this.fb.nonNullable.control(''),
    date_format: this.fb.nonNullable.control<ImportDateFormat>('MM/DD/YYYY'),
    decimal_separator: this.fb.nonNullable.control<'.' | ','>('.'),
    sign_convention: this.fb.nonNullable.control<ImportSignConvention>('signed'),
    default_category_id: this.fb.nonNullable.control(''),
  });

  constructor() {
    void this.bootstrap();
  }

  protected async bootstrap(): Promise<void> {
    try {
      const [accounts, categories] = await Promise.all([
        firstValueFrom(this.api.accounts(true)),
        firstValueFrom(this.api.categories(undefined, false)),
      ]);
      this.accounts.set(accounts);
      this.categories.set(categories);
      const first = accounts.find((account) => !account.is_archived);
      if (first) {
        this.uploadForm.controls.account_id.setValue(first.id);
      }
    } catch (error) {
      this.uploadError.set(ApiError.from(error).message);
    }
    await this.loadHistory();
  }

  protected async loadHistory(): Promise<void> {
    this.historyLoading.set(true);
    this.historyError.set(null);
    try {
      this.history.set(await firstValueFrom(this.api.importHistory()));
    } catch (error) {
      this.historyError.set(ApiError.from(error).message);
    } finally {
      this.historyLoading.set(false);
    }
  }

  protected onFileChange(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0] ?? null;
    this.file.set(file);
    this.uploadError.set(null);
    if (!file) {
      input.value = '';
    }
  }

  protected async upload(): Promise<void> {
    const file = this.file();
    if (!file) {
      this.uploadError.set('Choose a CSV file to import.');
      return;
    }
    if (this.uploadForm.invalid) {
      this.uploadForm.markAllAsTouched();
      return;
    }
    const value = this.uploadForm.getRawValue();
    if (!this.activeAccounts().some((account) => account.id === value.account_id)) {
      this.uploadError.set('Choose an active account.');
      return;
    }
    this.uploadError.set(null);
    this.uploading.set(true);
    try {
      const batch = await firstValueFrom(
        this.api.uploadImport(
          file,
          value.account_id,
          value.encoding || undefined,
          value.delimiter || undefined,
        ),
      );
      this.applyBatch(batch);
      await this.loadHistory();
    } catch (error) {
      this.uploadError.set(ApiError.from(error).message);
    } finally {
      this.uploading.set(false);
    }
  }

  private applyBatch(batch: ImportBatch): void {
    this.batch.set(batch);
    this.initMapping(batch);
    this.commitResult.set(null);
    this.mappingError.set(null);
    if (batch.status === 'committed') {
      this.step.set(4);
    } else if (batch.status === 'mapped') {
      this.step.set(3);
    } else {
      this.step.set(2);
    }
  }

  private initMapping(batch: ImportBatch): void {
    const existing = batch.mapping as Partial<ImportMappingPayload> | null;
    const source = (existing ?? batch.suggested_mapping) as Partial<ImportMappingPayload>;
    const mode =
      source.debit || source.credit || source.sign_convention === 'debit_credit'
        ? 'debit_credit'
        : 'amount';
    this.mappingForm.reset({
      mode,
      date: source.date ?? '',
      description: source.description ?? '',
      amount: source.amount ?? '',
      debit: source.debit ?? '',
      credit: source.credit ?? '',
      category: source.category ?? '',
      date_format: source.date_format ?? 'MM/DD/YYYY',
      decimal_separator: source.decimal_separator ?? '.',
      sign_convention:
        source.sign_convention === 'debit_credit' ? 'signed' : (source.sign_convention ?? 'signed'),
      default_category_id: source.default_category_id ?? '',
    });
  }

  protected setMode(mode: 'amount' | 'debit_credit'): void {
    this.mappingForm.controls.mode.setValue(mode);
  }

  protected async validateMapping(): Promise<void> {
    const batch = this.batch();
    if (!batch) {
      return;
    }
    this.mappingError.set(null);
    if (this.mappingForm.invalid) {
      this.mappingForm.markAllAsTouched();
      return;
    }
    const value = this.mappingForm.getRawValue();
    if (value.mode === 'amount' && !value.amount) {
      this.mappingError.set('Choose the column that holds the amount.');
      return;
    }
    if (value.mode === 'debit_credit' && (!value.debit || !value.credit)) {
      this.mappingError.set('Choose both a debit and a credit column.');
      return;
    }
    const payload: ImportMappingPayload = {
      date: value.date,
      description: value.description,
      amount: value.mode === 'amount' ? value.amount : null,
      debit: value.mode === 'debit_credit' ? value.debit : null,
      credit: value.mode === 'debit_credit' ? value.credit : null,
      category: value.category || null,
      date_format: value.date_format,
      decimal_separator: value.decimal_separator,
      sign_convention: value.mode === 'debit_credit' ? 'debit_credit' : value.sign_convention,
      default_category_id: value.default_category_id || null,
    };
    this.mappingSaving.set(true);
    try {
      const updated = await firstValueFrom(this.api.updateImportMapping(batch.id, payload));
      this.batch.set(updated);
      this.step.set(3);
    } catch (error) {
      this.mappingError.set(ApiError.from(error).message);
    } finally {
      this.mappingSaving.set(false);
    }
  }

  protected backToMapping(): void {
    const batch = this.batch();
    if (!batch || batch.status === 'committed') {
      return;
    }
    this.step.set(2);
  }

  protected async commit(): Promise<void> {
    const batch = this.batch();
    if (!batch) {
      return;
    }
    this.committing.set(true);
    try {
      const result = await firstValueFrom(this.api.commitImport(batch.id));
      this.commitResult.set(result);
      this.step.set(4);
      this.toast.success(
        `${result.imported_count} ${result.imported_count === 1 ? 'transaction' : 'transactions'} imported.`,
      );
      const detail = await firstValueFrom(this.api.importBatch(batch.id));
      this.batch.set(detail);
      await this.loadHistory();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.committing.set(false);
    }
  }

  protected async undoBatch(batch: ImportBatchSummary | ImportBatch): Promise<void> {
    if (
      !window.confirm(
        `Undo the import of ${batch.filename}? Its transactions are removed and the file can be imported again.`,
      )
    ) {
      return;
    }
    this.undoing.set(batch.id);
    try {
      const result = await firstValueFrom(this.api.undoImport(batch.id));
      this.toast.success(
        `${result.undone_count} ${result.undone_count === 1 ? 'transaction' : 'transactions'} removed.`,
      );
      await this.loadHistory();
      const current = this.batch();
      if (current && current.id === batch.id) {
        this.batch.set(await firstValueFrom(this.api.importBatch(batch.id)));
      }
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.undoing.set(null);
    }
  }

  protected async openBatch(summary: ImportBatchSummary): Promise<void> {
    try {
      const detail: ImportDetail = await firstValueFrom(this.api.importBatch(summary.id));
      this.applyBatch(detail);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }

  protected startOver(): void {
    this.step.set(1);
    this.file.set(null);
    this.batch.set(null);
    this.commitResult.set(null);
    this.uploadError.set(null);
    this.mappingError.set(null);
    this.uploadForm.patchValue({ encoding: '', delimiter: '' });
  }

  protected statusLabel(status: string): string {
    switch (status) {
      case 'analyzed':
        return 'Analyzed';
      case 'mapped':
        return 'Ready to import';
      case 'committed':
        return 'Committed';
      case 'failed':
        return 'Failed';
      default:
        return status;
    }
  }

  protected statusTone(status: string): string {
    switch (status) {
      case 'committed':
        return 'bg-positive-soft text-positive';
      case 'mapped':
        return 'bg-accent-soft text-accent-strong';
      case 'failed':
        return 'bg-negative-soft text-negative';
      default:
        return 'bg-surface-muted text-ink-muted';
    }
  }

  protected rowTone(status: ImportRowStatus): string {
    switch (status) {
      case 'valid':
        return 'bg-positive-soft text-positive';
      case 'imported':
        return 'bg-accent-soft text-accent-strong';
      case 'duplicate':
        return 'bg-warning/10 text-warning';
      default:
        return 'bg-negative-soft text-negative';
    }
  }

  protected rowLabel(status: ImportRowStatus): string {
    switch (status) {
      case 'valid':
        return 'Valid';
      case 'imported':
        return 'Imported';
      case 'duplicate':
        return 'Duplicate';
      default:
        return 'Invalid';
    }
  }

  protected signedRowAmount(row: ImportRowPreview): string {
    if (row.amount_minor === null) {
      return '—';
    }
    const sign = row.kind === 'income' ? '+' : '−';
    return `${sign}${formatMoney(row.amount_minor, this.currency())}`;
  }

  protected rowErrors(row: ImportRowPreview): string {
    return row.errors.map((error) => error.message).join(' ');
  }

  protected canUndo(batch: ImportBatchSummary | ImportBatch): boolean {
    return batch.status === 'committed' && !batch.undone_at;
  }

  protected delimiterLabel(value: string): string {
    if (value === ';') {
      return 'Semicolon';
    }
    if (value === '\t') {
      return 'Tab';
    }
    return 'Comma';
  }

  protected formatDate = formatDate;

  protected formatTimestamp(value: string | null): string {
    if (!value) {
      return '—';
    }
    return new Date(value).toLocaleString(undefined, {
      dateStyle: 'medium',
      timeStyle: 'short',
    });
  }

  protected categoryLabel(category: Category): string {
    return `${category.name} · ${category.kind}`;
  }
}
