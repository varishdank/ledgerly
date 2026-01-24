import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { firstValueFrom } from 'rxjs';
import { ApiError } from '../../core/api-error';
import { AuthStore } from '../../core/auth/auth-store';
import { FinanceApi } from '../../core/finance-api';
import {
  currentMonthKeyIn,
  formatMoney,
  formatMonth,
  majorFromMinor,
  minorFromInput,
  shiftMonth,
} from '../../core/money';
import { BudgetItem, BudgetResponse, BudgetSuggestion, Category } from '../../core/models';
import { ToastService } from '../../core/toast.service';

@Component({
  selector: 'app-budgets-page',
  imports: [ReactiveFormsModule],
  templateUrl: './budgets-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BudgetsPage {
  private readonly api = inject(FinanceApi);
  private readonly auth = inject(AuthStore);
  private readonly toast = inject(ToastService);
  private readonly fb = inject(FormBuilder);

  protected readonly month = signal(currentMonthKeyIn(this.auth.user()?.timezone));
  protected readonly currentMonth = currentMonthKeyIn(this.auth.user()?.timezone);
  protected readonly data = signal<BudgetResponse | null>(null);
  protected readonly suggestions = signal<BudgetSuggestion[]>([]);
  protected readonly categories = signal<Category[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);

  protected readonly editingId = signal<string | null>(null);
  protected readonly editingValue = signal('');
  protected readonly deleting = signal<string | null>(null);

  protected readonly formOpen = signal(false);
  protected readonly saving = signal(false);
  protected readonly formError = signal<string | null>(null);

  protected readonly formatMoney = formatMoney;
  protected readonly formatMonth = formatMonth;
  protected readonly currency = computed(() => this.auth.user()?.base_currency ?? 'USD');

  protected readonly items = computed(() => this.data()?.items ?? []);
  protected readonly summary = computed(() => this.data()?.summary ?? null);
  protected readonly availableCategories = computed(() => {
    const budgeted = new Set(this.items().map((item) => item.category_id));
    return this.categories().filter(
      (category) => !category.is_archived && !budgeted.has(category.id),
    );
  });
  protected readonly usefulSuggestions = computed(() => {
    const budgeted = new Set(this.items().map((item) => item.category_id));
    return this.suggestions().filter(
      (suggestion) => suggestion.suggested_limit_minor > 0 && !budgeted.has(suggestion.category_id),
    );
  });
  protected readonly summaryUsedPct = computed(() => {
    const summary = this.summary();
    if (!summary || summary.budgeted_minor === 0) {
      return 0;
    }
    return Math.min(100, Math.round((summary.spent_minor / summary.budgeted_minor) * 100));
  });

  protected readonly form = this.fb.nonNullable.group({
    category_id: this.fb.nonNullable.control('', [Validators.required]),
    limit: this.fb.nonNullable.control('', [Validators.required]),
  });

  constructor() {
    void this.load();
  }

  protected async load(): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    try {
      const month = this.month();
      const [budgets, suggestions, categories] = await Promise.all([
        firstValueFrom(this.api.budgets(month)),
        firstValueFrom(this.api.budgetSuggestions(month)),
        firstValueFrom(this.api.categories('expense', false)),
      ]);
      this.data.set(budgets);
      this.suggestions.set(suggestions.items);
      this.categories.set(categories);
    } catch (error) {
      this.error.set(ApiError.from(error).message);
    } finally {
      this.loading.set(false);
    }
  }

  protected async shift(delta: number): Promise<void> {
    this.month.set(shiftMonth(this.month(), delta));
    this.cancelEdit();
    await this.load();
  }

  protected async goToCurrent(): Promise<void> {
    this.month.set(this.currentMonth);
    await this.load();
  }

  protected openCreate(): void {
    const first = this.availableCategories()[0];
    this.form.reset({ category_id: first?.id ?? '', limit: '' });
    this.formError.set(null);
    this.formOpen.set(true);
  }

  protected closeForm(): void {
    if (this.saving()) {
      return;
    }
    this.formOpen.set(false);
  }

  protected async submit(): Promise<void> {
    this.formError.set(null);
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const value = this.form.getRawValue();
    const limit = minorFromInput(value.limit, this.currency());
    if (!value.category_id) {
      this.formError.set('Choose a category.');
      return;
    }
    if (limit === null || limit < 1) {
      this.formError.set('Enter a limit greater than zero.');
      return;
    }
    this.saving.set(true);
    try {
      await firstValueFrom(
        this.api.upsertBudget({
          category_id: value.category_id,
          month: this.month(),
          limit_minor: limit,
        }),
      );
      this.toast.success('Budget saved.');
      this.formOpen.set(false);
      await this.load();
    } catch (error) {
      this.formError.set(ApiError.from(error).message);
    } finally {
      this.saving.set(false);
    }
  }

  protected startEdit(item: BudgetItem): void {
    this.editingId.set(item.id);
    this.editingValue.set(majorFromMinor(item.limit_minor, this.currency()));
  }

  protected cancelEdit(): void {
    this.editingId.set(null);
    this.editingValue.set('');
  }

  protected async saveEdit(item: BudgetItem): Promise<void> {
    const limit = minorFromInput(this.editingValue(), this.currency());
    if (limit === null || limit < 1) {
      this.toast.error('Enter a limit greater than zero.');
      return;
    }
    try {
      await firstValueFrom(
        this.api.upsertBudget({
          category_id: item.category_id,
          month: this.month(),
          limit_minor: limit,
        }),
      );
      this.toast.success(`${item.category_name} budget updated.`);
      this.cancelEdit();
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }

  protected async remove(item: BudgetItem): Promise<void> {
    if (
      !window.confirm(`Remove the ${item.category_name} budget for ${formatMonth(this.month())}?`)
    ) {
      return;
    }
    this.deleting.set(item.id);
    try {
      await firstValueFrom(this.api.deleteBudget(item.id));
      this.toast.success('Budget removed.');
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.deleting.set(null);
    }
  }

  protected async applySuggestion(suggestion: BudgetSuggestion): Promise<void> {
    try {
      await firstValueFrom(
        this.api.upsertBudget({
          category_id: suggestion.category_id,
          month: this.month(),
          limit_minor: suggestion.suggested_limit_minor,
        }),
      );
      this.toast.success(`${suggestion.name} budget set.`);
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }

  protected async applyAllSuggestions(): Promise<void> {
    const budgeted = new Set(this.items().map((item) => item.category_id));
    const picks = this.usefulSuggestions().filter(
      (suggestion) => !budgeted.has(suggestion.category_id),
    );
    if (picks.length === 0) {
      return;
    }
    try {
      await Promise.all(
        picks.map((suggestion) =>
          firstValueFrom(
            this.api.upsertBudget({
              category_id: suggestion.category_id,
              month: this.month(),
              limit_minor: suggestion.suggested_limit_minor,
            }),
          ),
        ),
      );
      this.toast.success(`${picks.length} budgets set from history.`);
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }

  protected barWidth(item: BudgetItem): number {
    return Math.min(100, Math.round(item.used_pct * 100));
  }

  protected barTone(item: BudgetItem): string {
    if (item.overspent) {
      return 'bg-negative';
    }
    if (item.used_pct >= 0.85) {
      return 'bg-warning';
    }
    return 'bg-accent';
  }

  protected remainingLabel(item: BudgetItem): string {
    if (item.remaining_minor < 0) {
      return `${formatMoney(-item.remaining_minor, this.currency())} over`;
    }
    return `${formatMoney(item.remaining_minor, this.currency())} left`;
  }
}
