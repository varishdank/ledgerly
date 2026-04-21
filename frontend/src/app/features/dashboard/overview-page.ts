import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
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
import { DashboardResponse, Goal } from '../../core/models';
import { ThemeService } from '../../core/theme.service';

Chart.register(...registerables);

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

  protected readonly month = signal(currentMonthKeyIn(this.auth.user()?.timezone));
  protected readonly data = signal<DashboardResponse | null>(null);
  protected readonly dueGoals = signal<Goal[]>([]);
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

  protected readonly chartData = computed<ChartData<'bar'>>(() => {
    const points = this.data()?.cashflow ?? [];
    const digits = currencyFractionDigits(this.currency());
    const scale = 10 ** digits;
    return {
      labels: points.map((point) => formatShortMonth(point.month)),
      datasets: [
        {
          label: 'Income',
          data: points.map((point) => point.income_minor / scale),
          backgroundColor: 'rgba(16, 185, 129, 0.85)',
          hoverBackgroundColor: 'rgba(16, 185, 129, 1)',
          borderRadius: 4,
          maxBarThickness: 18,
        },
        {
          label: 'Spending',
          data: points.map((point) => point.expense_minor / scale),
          backgroundColor: 'rgba(244, 63, 94, 0.75)',
          hoverBackgroundColor: 'rgba(244, 63, 94, 0.95)',
          borderRadius: 4,
          maxBarThickness: 18,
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

  protected readonly doughnutData = computed<ChartData<'doughnut'>>(() => {
    const categories = this.data()?.by_category ?? [];
    const scale = 10 ** currencyFractionDigits(this.currency());
    const fallbackPalette = [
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
    const toRgba = (hex: string, alpha: number): string => {
      const normalized = hex.replace('#', '');
      const expanded =
        normalized.length === 3
          ? normalized
              .split('')
              .map((char) => char + char)
              .join('')
          : normalized;
      const value = Number.parseInt(expanded, 16);
      const red = (value >> 16) & 255;
      const green = (value >> 8) & 255;
      const blue = value & 255;
      return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
    };
    const solidColors = categories.map(
      (category, index) => category.color ?? fallbackPalette[index % fallbackPalette.length],
    );
    return {
      labels: categories.map((category) => category.name),
      datasets: [
        {
          label: 'Spent',
          data: categories.map((category) => category.spent_minor / scale),
          backgroundColor: solidColors.map((color) => toRgba(color, 0.82)),
          hoverBackgroundColor: solidColors,
          borderColor: this.cssColor('--surface', '#ffffff'),
          borderWidth: 2,
          hoverOffset: 8,
        },
      ],
    };
  });

  protected readonly doughnutOptions = computed<ChartConfiguration<'doughnut'>['options']>(() => {
    this.theme.isDark();
    const currency = this.currency();
    const scale = 10 ** currencyFractionDigits(currency);
    return {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '68%',
      plugins: {
        legend: { display: false },
        tooltip: {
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
  }

  protected cadenceUnit(cadence: Goal['cadence']): string {
    return cadence === 'weekly' ? 'week' : 'month';
  }

  protected changeMonth(value: string): void {
    if (!value) {
      return;
    }
    this.month.set(value);
    void this.load();
  }

  protected shiftMonth(delta: number): void {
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
