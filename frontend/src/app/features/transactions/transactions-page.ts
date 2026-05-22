import {
  ChangeDetectionStrategy,
  Component,
  HostListener,
  computed,
  inject,
  signal,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { ApiError } from '../../core/api-error';
import { AuthStore } from '../../core/auth/auth-store';
import { FinanceApi } from '../../core/finance-api';
import {
  currencyFractionDigits,
  currentMonthKeyIn,
  formatDayLabel,
  formatMoney,
  formatMonth,
  minorFromInput,
  monthEndExclusive,
  monthStart,
  shiftMonth,
  todayIsoIn,
} from '../../core/money';
import {
  Account,
  Category,
  CategoryKind,
  Tag,
  Transaction,
  TransactionFilters,
  TransactionListResponse,
} from '../../core/models';
import { ToastService } from '../../core/toast.service';

interface TransactionGroup {
  date: string;
  label: string;
  items: Transaction[];
  netMinor: number;
}

const PAGE_SIZE = 25;

@Component({
  selector: 'app-transactions-page',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './transactions-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class TransactionsPage {
  private readonly api = inject(FinanceApi);
  private readonly auth = inject(AuthStore);
  private readonly toast = inject(ToastService);
  private readonly fb = inject(FormBuilder);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);

  protected readonly month = signal(currentMonthKeyIn(this.auth.user()?.timezone));
  protected readonly currentMonth = currentMonthKeyIn(this.auth.user()?.timezone);
  protected readonly isAtCurrentMonth = computed(() => this.month() >= this.currentMonth);
  protected readonly kindFilter = signal<CategoryKind | ''>('');
  protected readonly accountFilter = signal('');
  protected readonly categoryFilter = signal('');
  protected readonly tagFilter = signal('');
  protected readonly search = signal('');
  protected readonly page = signal(1);
  protected readonly searchTerm = signal('');

  protected readonly accounts = signal<Account[]>([]);
  protected readonly categories = signal<Category[]>([]);
  protected readonly tags = signal<Tag[]>([]);
  protected readonly result = signal<TransactionListResponse | null>(null);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly exporting = signal(false);

  protected readonly formOpen = signal(false);
  protected readonly editingId = signal<string | null>(null);
  protected readonly saving = signal(false);
  protected readonly formError = signal<string | null>(null);
  protected readonly fieldErrors = signal<Record<string, string>>({});
  protected readonly selectedTags = signal<Set<string>>(new Set());

  protected readonly currency = computed(() => this.auth.user()?.base_currency ?? 'USD');
  protected readonly monthLabel = computed(() => formatMonth(this.month()));
  protected readonly hasAccounts = computed(() =>
    this.accounts().some((account) => !account.is_archived),
  );

  protected readonly form = this.fb.nonNullable.group({
    kind: this.fb.nonNullable.control<CategoryKind>('expense'),
    account_id: this.fb.nonNullable.control('', Validators.required),
    category_id: this.fb.nonNullable.control('', Validators.required),
    amount: this.fb.nonNullable.control('', Validators.required),
    transaction_date: this.fb.nonNullable.control(
      todayIsoIn(this.auth.user()?.timezone),
      Validators.required,
    ),
    description: this.fb.nonNullable.control('', [Validators.required, Validators.maxLength(200)]),
    notes: this.fb.nonNullable.control('', [Validators.maxLength(2000)]),
  });

  private readonly formKind = toSignal(this.form.controls.kind.valueChanges, {
    initialValue: this.form.controls.kind.value,
  });

  protected readonly formCategories = computed(() => {
    const kind = this.formKind();
    const current = this.form.controls.category_id.value;
    return this.categories().filter(
      (category) => category.kind === kind && (!category.is_archived || category.id === current),
    );
  });

  protected readonly groups = computed<TransactionGroup[]>(() => {
    const groups = new Map<string, Transaction[]>();
    for (const item of this.result()?.items ?? []) {
      const bucket = groups.get(item.transaction_date) ?? [];
      bucket.push(item);
      groups.set(item.transaction_date, bucket);
    }
    return [...groups.entries()].map(([date, items]) => ({
      date,
      label: formatDayLabel(date),
      items,
      netMinor: items.reduce(
        (sum, item) => sum + (item.kind === 'income' ? item.amount_minor : -item.amount_minor),
        0,
      ),
    }));
  });

  protected readonly filteredCategories = computed(() => {
    const kind = this.kindFilter();
    return kind
      ? this.categories().filter((category) => category.kind === kind)
      : this.categories();
  });

  protected readonly rangeLabel = computed(() => {
    const data = this.result();
    if (!data || data.meta.total === 0) {
      return '0 transactions';
    }
    const start = (data.meta.page - 1) * data.meta.page_size + 1;
    const end = Math.min(data.meta.page * data.meta.page_size, data.meta.total);
    return `${start}–${end} of ${data.meta.total}`;
  });

  protected readonly formatMoney = formatMoney;
  protected readonly today = computed(() => todayIsoIn(this.auth.user()?.timezone));

  private searchTimer: ReturnType<typeof setTimeout> | null = null;
  private filtersLoaded = false;

  constructor() {
    void this.bootstrap();
  }

  protected async bootstrap(): Promise<void> {
    try {
      const [accounts, categories, tags] = await Promise.all([
        firstValueFrom(this.api.accounts(true)),
        firstValueFrom(this.api.categories(undefined, true)),
        firstValueFrom(this.api.tags()),
      ]);
      this.accounts.set(accounts);
      this.categories.set(categories);
      this.tags.set(tags);
      this.filtersLoaded = true;
      await this.load();
      if (this.route.snapshot.queryParamMap.get('new') === '1') {
        void this.router.navigate([], {
          relativeTo: this.route,
          queryParams: {},
          replaceUrl: true,
        });
        if (this.hasAccounts()) {
          this.openCreate();
        }
      }
    } catch (error) {
      this.error.set(ApiError.from(error).message);
      this.loading.set(false);
    }
  }

  protected async load(): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    const filters = this.buildFilters();
    try {
      this.result.set(await firstValueFrom(this.api.transactions(filters)));
    } catch (error) {
      this.error.set(ApiError.from(error).message);
    } finally {
      this.loading.set(false);
    }
  }

  private buildFilters(): TransactionFilters {
    const month = this.month();
    const filters: TransactionFilters = {
      date_from: monthStart(month),
      date_to: monthEndExclusive(month),
      page: this.page(),
      page_size: PAGE_SIZE,
      sort: '-date',
    };
    if (this.kindFilter()) {
      filters.kind = this.kindFilter() as CategoryKind;
    }
    if (this.accountFilter()) {
      filters.account_id = [this.accountFilter()];
    }
    if (this.categoryFilter()) {
      filters.category_id = [this.categoryFilter()];
    }
    if (this.tagFilter()) {
      filters.tag_id = [this.tagFilter()];
    }
    if (this.searchTerm()) {
      filters.q = this.searchTerm();
    }
    return filters;
  }

  protected async exportCsv(): Promise<void> {
    this.exporting.set(true);
    try {
      const response = await firstValueFrom(this.api.exportTransactionsCsv(this.buildFilters()));
      const blob = response.body ?? new Blob();
      const disposition = response.headers.get('content-disposition') ?? '';
      const filename =
        /filename="?([^";]+)"?/.exec(disposition)?.[1] ?? 'ledgerly-transactions.csv';
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      link.click();
      URL.revokeObjectURL(url);
      const count = response.headers.get('x-total-count');
      this.toast.success(count ? `Exported ${count} transactions.` : 'Transactions exported.');
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.exporting.set(false);
    }
  }

  protected shiftMonth(delta: number): void {
    if (delta > 0 && this.isAtCurrentMonth()) {
      return;
    }
    this.month.set(shiftMonth(this.month(), delta));
    this.page.set(1);
    void this.load();
  }

  protected changeMonth(value: string): void {
    if (!value) {
      return;
    }
    this.month.set(value > this.currentMonth ? this.currentMonth : value);
    this.page.set(1);
    void this.load();
  }

  protected setKindFilter(value: string): void {
    this.kindFilter.set(value as CategoryKind | '');
    this.categoryFilter.set('');
    this.page.set(1);
    void this.load();
  }

  protected setAccountFilter(value: string): void {
    this.accountFilter.set(value);
    this.page.set(1);
    void this.load();
  }

  protected setCategoryFilter(value: string): void {
    this.categoryFilter.set(value);
    this.page.set(1);
    void this.load();
  }

  protected setTagFilter(value: string): void {
    this.tagFilter.set(value);
    this.page.set(1);
    void this.load();
  }

  // Debounced so we aren't querying on every keystroke; the input itself
  // updates immediately via the signal, only the search term lags.
  protected onSearch(event: Event): void {
    const value = (event.target as HTMLInputElement).value;
    this.search.set(value);
    if (this.searchTimer) {
      clearTimeout(this.searchTimer);
    }
    this.searchTimer = setTimeout(() => {
      this.searchTerm.set(value.trim());
      this.page.set(1);
      void this.load();
    }, 300);
  }

  protected clearFilters(): void {
    this.kindFilter.set('');
    this.accountFilter.set('');
    this.categoryFilter.set('');
    this.tagFilter.set('');
    this.search.set('');
    this.searchTerm.set('');
    this.page.set(1);
    void this.load();
  }

  protected hasActiveFilters(): boolean {
    return !!(
      this.kindFilter() ||
      this.accountFilter() ||
      this.categoryFilter() ||
      this.tagFilter() ||
      this.searchTerm()
    );
  }

  protected goToPage(page: number): void {
    const totalPages = this.result()?.meta.total_pages ?? 1;
    const target = Math.min(Math.max(page, 1), Math.max(totalPages, 1));
    if (target === this.page()) {
      return;
    }
    this.page.set(target);
    void this.load();
  }

  protected openCreate(): void {
    this.editingId.set(null);
    this.form.reset({
      kind: 'expense',
      account_id: this.accounts().find((account) => !account.is_archived)?.id ?? '',
      category_id: '',
      amount: '',
      transaction_date: this.today(),
      description: '',
      notes: '',
    });
    this.selectedTags.set(new Set());
    this.formError.set(null);
    this.fieldErrors.set({});
    this.formOpen.set(true);
    queueMicrotask(() => this.ensureCategory());
  }

  protected openEdit(transaction: Transaction): void {
    this.editingId.set(transaction.id);
    this.form.reset({
      kind: transaction.kind,
      account_id: transaction.account.id,
      category_id: transaction.category.id,
      amount: (transaction.amount_minor / 10 ** this.fractionDigits()).toFixed(
        this.fractionDigits(),
      ),
      transaction_date: transaction.transaction_date,
      description: transaction.description,
      notes: transaction.notes ?? '',
    });
    this.selectedTags.set(new Set(transaction.tags.map((tag) => tag.id)));
    this.formError.set(null);
    this.fieldErrors.set({});
    this.formOpen.set(true);
  }

  protected closeForm(): void {
    if (this.saving()) {
      return;
    }
    this.formOpen.set(false);
  }

  protected setFormKind(kind: CategoryKind): void {
    this.form.controls.kind.setValue(kind);
    this.form.controls.category_id.setValue('');
    this.ensureCategory();
  }

  protected onCategoryChange(value: string): void {
    this.form.controls.category_id.setValue(value);
  }

  protected toggleTag(tagId: string): void {
    const next = new Set(this.selectedTags());
    if (next.has(tagId)) {
      next.delete(tagId);
    } else if (next.size < 10) {
      next.add(tagId);
    } else {
      this.toast.error('A transaction can carry at most 10 tags.');
    }
    this.selectedTags.set(next);
  }

  protected isTagSelected(tagId: string): boolean {
    return this.selectedTags().has(tagId);
  }

  protected fieldError(field: string): string | null {
    return this.fieldErrors()[field] ?? null;
  }

  protected async submitForm(): Promise<void> {
    this.formError.set(null);
    this.fieldErrors.set({});
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const value = this.form.getRawValue();
    const amountMinor = minorFromInput(value.amount, this.currency());
    if (amountMinor === null || amountMinor <= 0) {
      this.fieldErrors.set({
        amount: 'Enter an amount greater than zero.',
      });
      return;
    }

    this.saving.set(true);
    const payload = {
      account_id: value.account_id,
      category_id: value.category_id,
      amount_minor: amountMinor,
      transaction_date: value.transaction_date,
      description: value.description.trim(),
      notes: value.notes.trim() ? value.notes.trim() : null,
      tag_ids: [...this.selectedTags()],
    };

    try {
      const editingId = this.editingId();
      if (editingId) {
        await firstValueFrom(this.api.updateTransaction(editingId, payload));
        this.toast.success('Transaction updated.');
      } else {
        await firstValueFrom(this.api.createTransaction(payload));
        this.toast.success('Transaction added.');
      }
      this.formOpen.set(false);
      await this.load();
    } catch (error) {
      const apiError = error instanceof ApiError ? error : ApiError.from(error);
      this.formError.set(apiError.message);
      this.fieldErrors.set(
        Object.fromEntries(apiError.details.map((detail) => [detail.field, detail.message])),
      );
    } finally {
      this.saving.set(false);
    }
  }

  protected async remove(transaction: Transaction): Promise<void> {
    try {
      await firstValueFrom(this.api.deleteTransaction(transaction.id));
      if (this.groups().length === 1 && (this.result()?.items.length ?? 0) === 1) {
        this.page.update((page) => Math.max(1, page - 1));
      }
      await this.load();
      this.toast.success('Transaction deleted.', {
        label: 'Undo',
        run: () => void this.restore(transaction),
      });
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }

  private async restore(transaction: Transaction): Promise<void> {
    try {
      await firstValueFrom(this.api.restoreTransaction(transaction.id));
      await this.load();
      this.toast.success('Transaction restored.');
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }

  protected signedAmount(transaction: Transaction): string {
    const sign = transaction.kind === 'income' ? '+' : '−';
    return `${sign}${formatMoney(transaction.amount_minor, this.currency())}`;
  }

  protected signedMinor(minor: number): string {
    const sign = minor > 0 ? '+' : minor < 0 ? '−' : '';
    return `${sign}${formatMoney(Math.abs(minor), this.currency())}`;
  }

  protected accountLabel(account: Account): string {
    return account.is_archived ? `${account.name} (archived)` : account.name;
  }

  private ensureCategory(): void {
    queueMicrotask(() => {
      if (this.form.controls.category_id.value) {
        return;
      }
      const first = this.formCategories()[0];
      if (first) {
        this.form.controls.category_id.setValue(first.id);
      }
    });
  }

  protected fractionDigits(): number {
    return currencyFractionDigits(this.currency());
  }

  @HostListener('document:keydown.escape')
  protected onEscape(): void {
    if (this.formOpen() && !this.saving()) {
      this.formOpen.set(false);
    }
  }

  /** `N` opens the quick-add form; `/` focuses search. Ignored while typing or in a dialog. */
  @HostListener('document:keydown', ['$event'])
  protected onShortcut(event: KeyboardEvent): void {
    if (this.formOpen() || event.metaKey || event.ctrlKey || event.altKey) {
      return;
    }
    const target = event.target as HTMLElement | null;
    const tag = target?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target?.isContentEditable) {
      return;
    }
    if (event.key === 'n' || event.key === 'N') {
      if (this.hasAccounts()) {
        event.preventDefault();
        this.openCreate();
      }
    } else if (event.key === '/') {
      event.preventDefault();
      document.getElementById('transaction-search')?.focus();
    }
  }

  protected readonly isReady = () => this.filtersLoaded;
}
