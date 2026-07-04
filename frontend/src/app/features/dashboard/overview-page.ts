import {
  ChangeDetectionStrategy,
  Component,
  HostListener,
  computed,
  inject,
  signal,
} from '@angular/core';
import { Router, RouterLink } from '@angular/router';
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
  formatMonth,
  formatPercent,
  formatShortMonth,
  shiftMonth,
} from '../../core/money';
import { Account, DashboardResponse, Goal } from '../../core/models';
import { ThemeService } from '../../core/theme.service';

Chart.register(...registerables);

const FALLBACK_PALETTE = [
  '#4F46E5',
  '#0E9384',
  '#D97706',
  '#BE123C',
  '#0369A1',
  '#7C3AED',
  '#DB2777',
  '#65A30D',
  '#0891B2',
  '#EA580C',
  '#4338CA',
  '#64748B',
];

function parseHex(hex: string): [number, number, number] {
  const normalized = hex.replace('#', '');
  const expanded =
    normalized.length === 3
      ? normalized
          .split('')
          .map((char) => char + char)
          .join('')
      : normalized;
  const value = Number.parseInt(expanded, 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

/** Soften a category colour toward white for the chart's resting state. */
function blendWithWhite(hex: string, amount: number): string {
  const [red, green, blue] = parseHex(hex);
  const mix = (channel: number) => Math.round(channel + (255 - channel) * amount);
  return `rgb(${mix(red)}, ${mix(green)}, ${mix(blue)})`;
}

@Component({
  selector: 'app-overview-page',
  imports: [RouterLink, BaseChartDirective],
  templateUrl: './overview-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class OverviewPage {
  private readonly auth = inject(AuthStore);
  private readonly api = inject(FinanceApi);
  private readonly theme = inject(ThemeService);
  private readonly router = inject(Router);

  protected readonly month = signal(currentMonthKeyIn(this.auth.user()?.timezone));
  protected readonly currentMonth = currentMonthKeyIn(this.auth.user()?.timezone);
  protected readonly isAtCurrentMonth = computed(() => this.month() >= this.currentMonth);
  protected readonly data = signal<DashboardResponse | null>(null);
  protected readonly dueGoals = signal<Goal[]>([]);
  protected readonly accounts = signal<Account[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);

  protected readonly user = this.auth.user;
  protected readonly currency = computed(() => this.auth.user()?.base_currency ?? 'USD');
  protected readonly monthLabel = computed(() => formatMonth(this.month()));
  protected readonly firstName = computed(
    () => this.auth.user()?.display_name?.split(/\s+/)[0] ?? 'there',
  );
  protected readonly greeting = computed(() => {
    const hour = new Date().getHours();
    if (hour < 12) {
      return 'Good morning';
    }
    if (hour < 18) {
      return 'Good afternoon';
    }
    return 'Good evening';
  });
  protected readonly isEmpty = computed(() => {
    const data = this.data();
    return !!data && data.kpis.transaction_count === 0 && data.by_category.length === 0;
  });

  protected readonly chartData = computed<ChartData<'line'>>(() => {
    const points = this.data()?.spending_trend ?? [];
    const digits = currencyFractionDigits(this.currency());
    const scale = 10 ** digits;
    const accent = this.cssColor('--accent', '#4F46E5');
    const accentRgb = parseHex(accent);
    return {
      labels: points.map((point) => String(point.day)),
      datasets: [
        {
          label: 'This month',
          data: points.map((point) =>
            point.current_minor === null ? null : point.current_minor / scale,
          ),
          borderColor: accent,
          backgroundColor: `rgba(${accentRgb[0]}, ${accentRgb[1]}, ${accentRgb[2]}, 0.14)`,
          fill: true,
          tension: 0.35,
          borderWidth: 2.5,
          pointRadius: 0,
          pointHoverRadius: 5,
          pointHoverBackgroundColor: accent,
          spanGaps: false,
        },
        {
          label: 'Last month',
          data: points.map((point) => point.previous_minor / scale),
          borderColor: 'rgba(244, 63, 94, 0.85)',
          backgroundColor: 'rgba(244, 63, 94, 0.08)',
          fill: true,
          tension: 0.35,
          borderWidth: 2,
          borderDash: [6, 4],
          pointRadius: 0,
          pointHoverRadius: 5,
          pointHoverBackgroundColor: 'rgba(244, 63, 94, 1)',
          spanGaps: false,
        },
      ],
    };
  });

  protected readonly chartOptions = computed<ChartConfiguration<'line'>['options']>(() => {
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
          opacity: 1,
          backgroundColor: '#111827',
          titleColor: '#f9fafb',
          bodyColor: '#f9fafb',
          borderColor: 'rgba(255, 255, 255, 0.18)',
          borderWidth: 1,
          padding: 10,
          cornerRadius: 8,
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

  protected readonly doughnutData = computed<ChartData<'doughnut'>>(() => {
    const categories = this.data()?.by_category ?? [];
    const scale = 10 ** currencyFractionDigits(this.currency());
    const solidColors = categories.map(
      (category, index) => category.color ?? FALLBACK_PALETTE[index % FALLBACK_PALETTE.length],
    );
    // Slivers under 2% merge into a single "Other" segment so the ring stays readable.
    const slices: { label: string; minor: number; color: string }[] = [];
    let otherMinor = 0;
    categories.forEach((category, index) => {
      if (category.share >= 0.02) {
        slices.push({
          label: category.name,
          minor: category.spent_minor,
          color: solidColors[index],
        });
      } else {
        otherMinor += category.spent_minor;
      }
    });
    if (otherMinor > 0) {
      slices.push({ label: 'Other', minor: otherMinor, color: '#94A3B8' });
    }
    return {
      labels: slices.map((slice) => slice.label),
      datasets: [
        {
          label: 'Spent',
          data: slices.map((slice) => slice.minor / scale),
          backgroundColor: slices.map((slice) => blendWithWhite(slice.color, 0.14)),
          hoverBackgroundColor: slices.map((slice) => slice.color),
          borderWidth: 0,
          spacing: 3,
          hoverOffset: 6,
        },
      ],
    };
  });

  protected sliceColor(color: string | null, index: number): string {
    return blendWithWhite(color ?? FALLBACK_PALETTE[index % FALLBACK_PALETTE.length], 0.14);
  }

  protected readonly doughnutOptions = computed<ChartConfiguration<'doughnut'>['options']>(() => {
    this.theme.isDark();
    const currency = this.currency();
    const scale = 10 ** currencyFractionDigits(currency);
    return {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '72%',
      layout: { padding: 10 },
      plugins: {
        legend: { display: false },
        tooltip: {
          opacity: 1,
          backgroundColor: '#111827',
          titleColor: '#f9fafb',
          bodyColor: '#f9fafb',
          borderColor: 'rgba(255, 255, 255, 0.18)',
          borderWidth: 1,
          padding: 10,
          cornerRadius: 8,
          displayColors: true,
          callbacks: {
            label: (context) =>
              `${context.label}: ${formatMoney(Math.round(Number(context.raw) * scale), currency)}`,
          },
        },
      },
    };
  });

  protected readonly formatMoney = formatMoney;
  protected readonly formatMoneyCompact = formatMoneyCompact;
  protected readonly formatPercent = formatPercent;
  protected readonly formatDelta = formatDelta;

  protected readonly formatPoints = (value: number | null): string =>
    value === null ? 'No prior data' : `${value > 0 ? '+' : ''}${(value * 100).toFixed(1)} pts`;

  constructor() {
    void this.load();
  }

  protected async load(): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    try {
      this.data.set(await firstValueFrom(this.api.dashboard(this.month())));
    } catch (error) {
      this.error.set(ApiError.from(error).message);
    } finally {
      this.loading.set(false);
    }
    try {
      const goals = await firstValueFrom(this.api.goals(false));
      this.dueGoals.set(goals.filter((goal) => goal.reminder_due));
    } catch {
      this.dueGoals.set([]);
    }
    try {
      this.accounts.set(await firstValueFrom(this.api.accounts(false)));
    } catch {
      this.accounts.set([]);
    }
  }

  protected readonly totalBalance = computed(() =>
    this.accounts().reduce((sum, account) => sum + account.balance_minor, 0),
  );

  protected readonly cashflowStats = computed(() => {
    const points = this.data()?.cashflow ?? [];
    const hasActivity = points.some((point) => point.income_minor + point.expense_minor > 0);
    if (points.length === 0 || !hasActivity) {
      return null;
    }
    const avg = (pick: (point: (typeof points)[number]) => number) =>
      Math.round(points.reduce((sum, point) => sum + pick(point), 0) / points.length);
    const best = points.reduce((a, b) => (b.net_minor > a.net_minor ? b : a), points[0]);
    return {
      avgIncome: avg((point) => point.income_minor),
      avgExpense: avg((point) => point.expense_minor),
      bestMonth: best.month,
      bestNet: best.net_minor,
    };
  });

  // Insights are derived from the 12-month cashflow series already on the
  // page. Each one is guarded so sparse histories get fewer (or no)
  // insights instead of confident nonsense about £0 months.
  protected readonly insights = computed<string[]>(() => {
    const points = this.data()?.cashflow ?? [];
    const currency = this.currency();
    const result: string[] = [];
    const activeMonths = points.filter(
      (point) => point.income_minor + point.expense_minor > 0,
    ).length;
    if (activeMonths === 0) {
      return result;
    }
    if (points.length >= 2) {
      const biggest = points.reduce(
        (a, b) => (b.expense_minor > a.expense_minor ? b : a),
        points[0],
      );
      if (biggest.expense_minor > 0) {
        result.push(
          `Your biggest spending month was ${formatMonth(biggest.month)} at ${formatMoney(biggest.expense_minor, currency)}.`,
        );
      }
    }
    if (points.length >= 6) {
      const recent3 = points.slice(-3);
      const prior3 = points.slice(-6, -3);
      const avg = (rows: typeof points, pick: 'income_minor' | 'expense_minor') =>
        rows.reduce((sum, point) => sum + point[pick], 0) / rows.length;
      const recentAvg = avg(recent3, 'expense_minor');
      const priorAvg = avg(prior3, 'expense_minor');
      if (recentAvg > 0 && priorAvg > 0) {
        const pct = ((recentAvg - priorAvg) / priorAvg) * 100;
        const comparison =
          Math.abs(pct) < 0.05
            ? 'in line with prior'
            : `${Math.abs(pct).toFixed(1)}% ${pct >= 0 ? 'more' : 'less'} than prior`;
        result.push(
          `Spending averaged ${formatMoney(Math.round(recentAvg), currency)}/month over the last 3 months — ${comparison}.`,
        );
      }
    }
    if (activeMonths >= 2) {
      const positive = points.filter((point) => point.net_minor > 0).length;
      result.push(`Income beat spending in ${positive} of the last ${points.length} months.`);
    }
    return result;
  });

  protected readonly formatMonth = formatMonth;

  /** `N` jumps to Transactions with the quick-add form already open. */
  @HostListener('document:keydown', ['$event'])
  protected onShortcut(event: KeyboardEvent): void {
    if (event.metaKey || event.ctrlKey || event.altKey) {
      return;
    }
    const target = event.target as HTMLElement | null;
    const tag = target?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target?.isContentEditable) {
      return;
    }
    if (event.key === 'n' || event.key === 'N') {
      event.preventDefault();
      void this.router.navigate(['/transactions'], { queryParams: { new: '1' } });
    }
  }

  protected cadenceUnit(cadence: Goal['cadence']): string {
    return cadence === 'weekly' ? 'week' : 'month';
  }

  protected changeMonth(value: string): void {
    if (!value) {
      return;
    }
    this.month.set(value > this.currentMonth ? this.currentMonth : value);
    void this.load();
  }

  protected shiftMonth(delta: number): void {
    if (delta > 0 && this.isAtCurrentMonth()) {
      return;
    }
    this.month.set(shiftMonth(this.month(), delta));
    void this.load();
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
