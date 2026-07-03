import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { Chart, ChartConfiguration, ChartData, registerables } from 'chart.js';
import { BaseChartDirective } from 'ng2-charts';
import { firstValueFrom } from 'rxjs';
import { ApiError } from '../../core/api-error';
import { AuthStore } from '../../core/auth/auth-store';
import { FinanceApi } from '../../core/finance-api';
import {
  currentMonthKeyIn,
  currencyFractionDigits,
  formatDelta,
  formatMoney,
  formatMoneyCompact,
  formatPercent,
  formatShortMonth,
  monthEndExclusive,
  monthStart,
  shiftMonth,
} from '../../core/money';
import {
  Account,
  Category,
  CategoryKind,
  PresetParams,
  ReportCategory,
  ReportFilters,
  ReportResponse,
  SavedPreset,
  Tag,
  TransactionFilters,
} from '../../core/models';
import { ThemeService } from '../../core/theme.service';
import { ToastService } from '../../core/toast.service';

Chart.register(...registerables);

type Preset = 'this-month' | 'last-month' | 'last-3' | 'last-6' | 'last-12' | 'ytd' | 'custom';
type SortKey = 'name' | 'current' | 'previous' | 'delta' | 'share' | 'count' | 'average';

const PRESETS: { value: Preset; label: string }[] = [
  { value: 'this-month', label: 'This month' },
  { value: 'last-month', label: 'Last month' },
  { value: 'last-3', label: 'Last 3 months' },
  { value: 'last-6', label: 'Last 6 months' },
  { value: 'last-12', label: 'Last 12 months' },
  { value: 'ytd', label: 'Year to date' },
  { value: 'custom', label: 'Custom range' },
];

function addDays(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

@Component({
  selector: 'app-analytics-page',
  imports: [BaseChartDirective],
  templateUrl: './analytics-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AnalyticsPage {
  private readonly api = inject(FinanceApi);
  private readonly auth = inject(AuthStore);
  private readonly toast = inject(ToastService);
  private readonly theme = inject(ThemeService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);

  protected readonly presets = PRESETS;
  protected readonly preset = signal<Preset>('last-3');
  protected readonly customFrom = signal('');
  protected readonly customTo = signal('');
  protected readonly accountFilter = signal('');
  protected readonly categoryFilter = signal('');
  protected readonly kindFilter = signal<CategoryKind | ''>('');
  protected readonly tagFilter = signal('');
  protected readonly search = signal('');

  protected readonly accounts = signal<Account[]>([]);
  protected readonly categories = signal<Category[]>([]);
  protected readonly tags = signal<Tag[]>([]);
  protected readonly savedPresets = signal<SavedPreset[]>([]);
  protected readonly presetName = signal('');
  protected readonly showPresetForm = signal(false);
  protected readonly savingPreset = signal(false);
  protected readonly deletingPresetId = signal<string | null>(null);
  protected readonly data = signal<ReportResponse | null>(null);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly exporting = signal(false);

  protected readonly sortKey = signal<SortKey>('current');
  protected readonly sortDirection = signal<1 | -1>(-1);

  protected readonly currency = computed(
    () => this.data()?.currency ?? this.auth.user()?.base_currency ?? 'USD',
  );

  protected readonly range = computed(() => this.rangeForPreset());

  protected readonly isEmpty = computed(() => {
    const data = this.data();
    return !!data && data.summary.transaction_count === 0;
  });

  protected readonly sortedCategories = computed<ReportCategory[]>(() => {
    const rows = [...(this.data()?.by_category ?? [])];
    const key = this.sortKey();
    const dir = this.sortDirection();
    const value = (row: ReportCategory): number | string => {
      switch (key) {
        case 'name':
          return row.name;
        case 'previous':
          return row.previous_minor ?? 0;
        case 'delta':
          return row.delta_minor ?? 0;
        case 'share':
          return row.share;
        case 'count':
          return row.transaction_count;
        case 'average':
          return row.average_minor;
        default:
          return row.current_minor;
      }
    };
    rows.sort((a, b) => {
      const av = value(a);
      const bv = value(b);
      const cmp = typeof av === 'string' ? av.localeCompare(String(bv)) : Number(av) - Number(bv);
      return cmp * dir;
    });
    return rows;
  });

  protected readonly chartData = computed<ChartData<'bar'>>(() => {
    const points = this.data()?.series ?? [];
    const scale = 10 ** currencyFractionDigits(this.currency());
    return {
      labels: points.map((point) => formatShortMonth(point.month)),
      datasets: [
        {
          label: 'Income',
          data: points.map((point) => point.income_minor / scale),
          backgroundColor: 'rgba(16, 185, 129, 0.85)',
          hoverBackgroundColor: 'rgba(16, 185, 129, 1)',
          borderRadius: 4,
          maxBarThickness: 22,
        },
        {
          label: 'Spending',
          data: points.map((point) => point.expense_minor / scale),
          backgroundColor: 'rgba(244, 63, 94, 0.75)',
          hoverBackgroundColor: 'rgba(244, 63, 94, 0.95)',
          borderRadius: 4,
          maxBarThickness: 22,
        },
      ],
    };
  });

  protected readonly chartOptions = computed<ChartConfiguration<'bar'>['options']>(() => {
    this.theme.isDark();
    const muted = this.cssColor('--ink-muted', '#667085');
    const line = this.cssColor('--line', '#e4e7ec');
    const currency = this.currency();
    const scale = 10 ** currencyFractionDigits(currency);
    const compact = new Intl.NumberFormat(undefined, {
      notation: 'compact',
      maximumFractionDigits: 1,
    });
    return {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: {
          position: 'bottom',
          labels: { color: muted, usePointStyle: true, boxWidth: 8, padding: 18 },
        },
        tooltip: {
          callbacks: {
            label: (context) =>
              `${context.dataset.label}: ${formatMoney(
                Math.round(Number(context.raw) * scale),
                currency,
              )}`,
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          border: { display: false },
          ticks: { color: muted, maxRotation: 0, autoSkipPadding: 12 },
        },
        y: {
          beginAtZero: true,
          grid: { color: line },
          border: { display: false },
          ticks: {
            color: muted,
            callback: (value) => compact.format(Number(value)),
          },
        },
      },
    };
  });

  protected readonly formatMoney = formatMoney;
  protected readonly formatMoneyCompact = formatMoneyCompact;
  protected readonly formatPercent = formatPercent;
  protected readonly formatDelta = formatDelta;

  private searchTimer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    this.readQueryParams();
    void this.bootstrap();
  }

  private readQueryParams(): void {
    const params = this.route.snapshot.queryParamMap;
    const preset = params.get('preset') as Preset | null;
    if (preset && PRESETS.some((item) => item.value === preset)) {
      this.preset.set(preset);
    }
    this.customFrom.set(params.get('from') ?? '');
    this.customTo.set(params.get('to') ?? '');
    this.accountFilter.set(params.get('account_id') ?? '');
    this.categoryFilter.set(params.get('category_id') ?? '');
    const kind = params.get('kind');
    if (kind === 'income' || kind === 'expense') {
      this.kindFilter.set(kind);
    }
    this.tagFilter.set(params.get('tag_id') ?? '');
    this.search.set(params.get('q') ?? '');
  }

  private buildQueryParams(): Record<string, string> {
    const params: Record<string, string> = { preset: this.preset() };
    if (this.preset() === 'custom') {
      if (this.customFrom()) params['from'] = this.customFrom();
      if (this.customTo()) params['to'] = this.customTo();
    }
    if (this.accountFilter()) params['account_id'] = this.accountFilter();
    if (this.categoryFilter()) params['category_id'] = this.categoryFilter();
    if (this.kindFilter()) params['kind'] = this.kindFilter();
    if (this.tagFilter()) params['tag_id'] = this.tagFilter();
    if (this.search().trim()) params['q'] = this.search().trim();
    return params;
  }

  private syncQueryParams(): void {
    void this.router.navigate([], {
      relativeTo: this.route,
      queryParams: this.buildQueryParams(),
      replaceUrl: true,
    });
  }

  private async bootstrap(): Promise<void> {
    try {
      const [accounts, categories, tags] = await Promise.all([
        firstValueFrom(this.api.accounts(true)),
        firstValueFrom(this.api.categories(undefined, true)),
        firstValueFrom(this.api.tags()),
      ]);
      this.accounts.set(accounts);
      this.categories.set(categories);
      this.tags.set(tags);
    } catch {
      // Filters are optional; the report still loads.
    }
    try {
      this.savedPresets.set(await firstValueFrom(this.api.analyticsPresets()));
    } catch {
      this.savedPresets.set([]);
    }
    await this.load();
  }

  private rangeForPreset(): { from: string; to: string } {
    const current = currentMonthKeyIn(this.auth.user()?.timezone);
    switch (this.preset()) {
      case 'last-month': {
        const month = shiftMonth(current, -1);
        return { from: monthStart(month), to: monthEndExclusive(month) };
      }
      case 'last-3':
        return { from: monthStart(shiftMonth(current, -2)), to: monthEndExclusive(current) };
      case 'last-6':
        return { from: monthStart(shiftMonth(current, -5)), to: monthEndExclusive(current) };
      case 'last-12':
        return { from: monthStart(shiftMonth(current, -11)), to: monthEndExclusive(current) };
      case 'ytd':
        return { from: `${current.slice(0, 4)}-01-01`, to: monthEndExclusive(current) };
      case 'custom': {
        const fallback = monthStart(shiftMonth(current, -2));
        const from = this.customFrom() || fallback;
        const to = this.customTo() ? addDays(this.customTo(), 1) : monthEndExclusive(current);
        return { from, to: to > from ? to : addDays(from, 1) };
      }
      default:
        return { from: monthStart(current), to: monthEndExclusive(current) };
    }
  }

  private buildReportFilters(): ReportFilters {
    const range = this.range();
    const filters: ReportFilters = {
      date_from: range.from,
      date_to: range.to,
      compare: 'previous_period',
    };
    if (this.accountFilter()) filters.account_id = [this.accountFilter()];
    if (this.categoryFilter()) filters.category_id = [this.categoryFilter()];
    if (this.tagFilter()) filters.tag_id = [this.tagFilter()];
    if (this.kindFilter()) filters.kind = this.kindFilter() as CategoryKind;
    if (this.search().trim()) filters.q = this.search().trim();
    return filters;
  }

  private buildTransactionFilters(): TransactionFilters {
    const report = this.buildReportFilters();
    const filters: TransactionFilters = {
      date_from: report.date_from,
      date_to: report.date_to,
    };
    if (report.account_id) filters.account_id = report.account_id;
    if (report.category_id) filters.category_id = report.category_id;
    if (report.tag_id) filters.tag_id = report.tag_id;
    if (report.kind) filters.kind = report.kind;
    if (report.q) filters.q = report.q;
    return filters;
  }

  protected async load(): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    try {
      this.data.set(await firstValueFrom(this.api.analyticsReport(this.buildReportFilters())));
    } catch (error) {
      this.error.set(ApiError.from(error).message);
    } finally {
      this.loading.set(false);
    }
  }

  private async reloadAndSync(): Promise<void> {
    this.syncQueryParams();
    await this.load();
  }

  protected setPreset(value: string): void {
    this.preset.set(value as Preset);
    void this.reloadAndSync();
  }

  protected currentPresetParams(): PresetParams {
    const query = this.buildQueryParams();
    const params: PresetParams = {};
    if (query['preset']) params.preset = query['preset'];
    if (query['from']) params.from = query['from'];
    if (query['to']) params.to = query['to'];
    if (query['account_id']) params.account_id = [query['account_id']];
    if (query['category_id']) params.category_id = [query['category_id']];
    if (query['tag_id']) params.tag_id = [query['tag_id']];
    if (query['kind']) params.kind = query['kind'] as CategoryKind;
    if (query['q']) params.q = query['q'];
    return params;
  }

  protected async savePreset(): Promise<void> {
    const name = this.presetName().trim();
    if (!name) {
      return;
    }
    this.savingPreset.set(true);
    try {
      const created = await firstValueFrom(
        this.api.createAnalyticsPreset(name, this.currentPresetParams()),
      );
      this.savedPresets.update((list) =>
        [...list, created].sort((a, b) => a.name.localeCompare(b.name)),
      );
      this.presetName.set('');
      this.showPresetForm.set(false);
      this.toast.success(`Preset “${created.name}” saved.`);
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.savingPreset.set(false);
    }
  }

  protected applyPreset(preset: SavedPreset): void {
    const params = preset.params;
    if (params.preset && PRESETS.some((item) => item.value === params.preset)) {
      this.preset.set(params.preset as Preset);
    }
    this.customFrom.set(params.from ?? '');
    this.customTo.set(params.to ?? '');
    this.accountFilter.set(params.account_id?.[0] ?? '');
    this.categoryFilter.set(params.category_id?.[0] ?? '');
    this.tagFilter.set(params.tag_id?.[0] ?? '');
    this.kindFilter.set(params.kind ?? '');
    this.search.set(params.q ?? '');
    void this.reloadAndSync();
  }

  protected async deletePreset(preset: SavedPreset): Promise<void> {
    this.deletingPresetId.set(preset.id);
    try {
      await firstValueFrom(this.api.deleteAnalyticsPreset(preset.id));
      this.savedPresets.update((list) => list.filter((entry) => entry.id !== preset.id));
      this.toast.success(`Preset “${preset.name}” deleted.`);
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.deletingPresetId.set(null);
    }
  }

  protected setCustomFrom(value: string): void {
    this.customFrom.set(value);
    void this.reloadAndSync();
  }

  protected setCustomTo(value: string): void {
    this.customTo.set(value);
    void this.reloadAndSync();
  }

  protected setAccountFilter(value: string): void {
    this.accountFilter.set(value);
    void this.reloadAndSync();
  }

  protected setCategoryFilter(value: string): void {
    this.categoryFilter.set(value);
    void this.reloadAndSync();
  }

  protected setKindFilter(value: string): void {
    this.kindFilter.set(value as CategoryKind | '');
    if (value) {
      this.categoryFilter.set('');
    }
    void this.reloadAndSync();
  }

  protected setTagFilter(value: string): void {
    this.tagFilter.set(value);
    void this.reloadAndSync();
  }

  protected onSearch(event: Event): void {
    const value = (event.target as HTMLInputElement).value;
    this.search.set(value);
    if (this.searchTimer) {
      clearTimeout(this.searchTimer);
    }
    this.searchTimer = setTimeout(() => {
      void this.reloadAndSync();
    }, 300);
  }

  protected clearFilters(): void {
    this.accountFilter.set('');
    this.categoryFilter.set('');
    this.kindFilter.set('');
    this.tagFilter.set('');
    this.search.set('');
    void this.reloadAndSync();
  }

  protected sortBy(key: SortKey): void {
    if (this.sortKey() === key) {
      this.sortDirection.update((dir) => (dir === 1 ? -1 : 1));
    } else {
      this.sortKey.set(key);
      this.sortDirection.set(key === 'name' ? 1 : -1);
    }
  }

  protected sortIndicator(key: SortKey): string {
    if (this.sortKey() !== key) {
      return '';
    }
    return this.sortDirection() === 1 ? '↑' : '↓';
  }

  protected async exportCsv(): Promise<void> {
    this.exporting.set(true);
    try {
      const response = await firstValueFrom(
        this.api.exportTransactionsCsv(this.buildTransactionFilters()),
      );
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

  protected accountLabel(account: Account): string {
    return account.is_archived ? `${account.name} (archived)` : account.name;
  }

  protected deltaTone(value: number | null, invert = false): string {
    if (value === null || value === 0) {
      return 'text-ink-muted';
    }
    const good = invert ? value < 0 : value > 0;
    return good ? 'text-positive' : 'text-negative';
  }

  private cssColor(variable: string, fallback: string): string {
    if (typeof window === 'undefined') {
      return fallback;
    }
    const value = getComputedStyle(document.documentElement).getPropertyValue(variable).trim();
    return value || fallback;
  }
}
