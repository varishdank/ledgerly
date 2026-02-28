import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { firstValueFrom } from 'rxjs';
import { ApiError } from '../../core/api-error';
import { AuthStore } from '../../core/auth/auth-store';
import { FinanceApi } from '../../core/finance-api';
import {
  currencyFractionDigits,
  formatDate,
  formatMoney,
  majorFromMinor,
  minorFromInput,
  todayIsoIn,
} from '../../core/money';
import { Goal, GoalContribution, GoalDetail, GoalPace, GoalState } from '../../core/models';
import { ToastService } from '../../core/toast.service';

const RING_CIRCUMFERENCE = 2 * Math.PI * 26;

@Component({
  selector: 'app-goals-page',
  imports: [ReactiveFormsModule],
  templateUrl: './goals-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class GoalsPage {
  private readonly api = inject(FinanceApi);
  private readonly auth = inject(AuthStore);
  private readonly toast = inject(ToastService);
  private readonly fb = inject(FormBuilder);

  protected readonly goals = signal<Goal[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly showArchived = signal(false);

  protected readonly formOpen = signal(false);
  protected readonly editingId = signal<string | null>(null);
  protected readonly saving = signal(false);
  protected readonly formError = signal<string | null>(null);

  protected readonly detail = signal<GoalDetail | null>(null);
  protected readonly detailOpen = signal(false);
  protected readonly detailLoading = signal(false);
  protected readonly deleting = signal(false);

  protected readonly contributionFormOpen = signal(false);
  protected readonly editingContributionId = signal<string | null>(null);
  protected readonly contributionSaving = signal(false);
  protected readonly contributionError = signal<string | null>(null);
  protected readonly contributionDeleting = signal<string | null>(null);

  protected readonly formatMoney = formatMoney;
  protected readonly formatDate = formatDate;
  protected readonly currency = computed(() => this.auth.user()?.base_currency ?? 'USD');
  protected readonly today = todayIsoIn(this.auth.user()?.timezone);

  protected readonly activeGoals = computed(() =>
    this.goals().filter((goal) => goal.status !== 'archived'),
  );
  protected readonly archivedGoals = computed(() =>
    this.goals().filter((goal) => goal.status === 'archived'),
  );

  protected readonly form = this.fb.nonNullable.group({
    name: this.fb.nonNullable.control('', [Validators.required, Validators.maxLength(80)]),
    target: this.fb.nonNullable.control('', [Validators.required]),
    deadline: this.fb.nonNullable.control(''),
    cadence: this.fb.nonNullable.control<'monthly' | 'weekly' | ''>(''),
    note: this.fb.nonNullable.control('', [Validators.maxLength(500)]),
  });

  protected readonly contributionForm = this.fb.nonNullable.group({
    amount: this.fb.nonNullable.control('', [Validators.required]),
    contributed_on: this.fb.nonNullable.control(this.today, [Validators.required]),
    note: this.fb.nonNullable.control('', [Validators.maxLength(500)]),
  });

  constructor() {
    void this.load();
  }

  protected async load(): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    try {
      this.goals.set(await firstValueFrom(this.api.goals(true)));
    } catch (error) {
      this.error.set(ApiError.from(error).message);
    } finally {
      this.loading.set(false);
    }
  }

  protected openCreate(): void {
    this.editingId.set(null);
    this.form.reset({ name: '', target: '', deadline: '', cadence: 'monthly', note: '' });
    this.formError.set(null);
    this.formOpen.set(true);
  }

  protected openEdit(goal: Goal): void {
    this.editingId.set(goal.id);
    this.form.reset({
      name: goal.name,
      target: majorFromMinor(goal.target_minor, this.currency()),
      deadline: goal.deadline ?? '',
      cadence: goal.cadence ?? '',
      note: goal.note ?? '',
    });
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
    const target = minorFromInput(value.target, this.currency());
    if (target === null || target < 1) {
      this.formError.set('Enter a target greater than zero.');
      return;
    }
    const payload = {
      name: value.name.trim(),
      target_minor: target,
      deadline: value.deadline || null,
      cadence: value.cadence ? value.cadence : null,
      note: value.note.trim() ? value.note.trim() : null,
    };

    this.saving.set(true);
    try {
      const editingId = this.editingId();
      if (editingId) {
        await firstValueFrom(this.api.updateGoal(editingId, payload));
        this.toast.success('Goal updated.');
      } else {
        await firstValueFrom(this.api.createGoal(payload));
        this.toast.success('Goal created.');
      }
      this.formOpen.set(false);
      await this.load();
      if (this.detailOpen()) {
        await this.openDetail(editingId ?? this.detail()?.id ?? '');
      }
    } catch (error) {
      this.formError.set(ApiError.from(error).message);
    } finally {
      this.saving.set(false);
    }
  }

  protected async openDetail(goalOrId: Goal | string): Promise<void> {
    const id = typeof goalOrId === 'string' ? goalOrId : goalOrId.id;
    if (!id) {
      return;
    }
    this.detailOpen.set(true);
    this.detailLoading.set(true);
    this.contributionFormOpen.set(false);
    this.contributionError.set(null);
    try {
      this.detail.set(await firstValueFrom(this.api.goal(id)));
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
      this.closeDetail();
    } finally {
      this.detailLoading.set(false);
    }
  }

  protected closeDetail(): void {
    this.detailOpen.set(false);
    this.detail.set(null);
    this.contributionFormOpen.set(false);
    this.editingContributionId.set(null);
  }

  protected async archive(goal: Goal): Promise<void> {
    if (
      !window.confirm(
        `Archive "${goal.name}"? Archived goals are hidden from the main list and cannot receive contributions.`,
      )
    ) {
      return;
    }
    try {
      await firstValueFrom(this.api.archiveGoal(goal.id));
      this.toast.success(`${goal.name} archived.`);
      this.closeDetail();
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }

  protected async remove(goal: Goal): Promise<void> {
    if (
      !window.confirm(
        `Delete "${goal.name}"? A goal can only be deleted once its contributions are removed.`,
      )
    ) {
      return;
    }
    this.deleting.set(true);
    try {
      await firstValueFrom(this.api.deleteGoal(goal.id));
      this.toast.success('Goal deleted.');
      this.closeDetail();
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.deleting.set(false);
    }
  }

  protected async openContribution(
    goal: Goal,
    suggestedAmountMinor?: number | null,
  ): Promise<void> {
    await this.openDetail(goal);
    if (this.detailOpen()) {
      this.toggleContributionForm(suggestedAmountMinor);
    }
  }

  protected toggleContributionForm(suggestedAmountMinor?: number | null): void {
    if (this.contributionFormOpen() && !this.editingContributionId()) {
      this.contributionFormOpen.set(false);
      return;
    }
    this.editingContributionId.set(null);
    this.contributionError.set(null);
    this.contributionForm.reset({
      amount:
        suggestedAmountMinor != null ? majorFromMinor(suggestedAmountMinor, this.currency()) : '',
      contributed_on: this.today,
      note: '',
    });
    this.contributionFormOpen.set(true);
  }

  protected async dismissReminder(goal: Goal): Promise<void> {
    try {
      await firstValueFrom(this.api.dismissGoalReminder(goal.id));
      await this.load();
      if (this.detailOpen()) {
        await this.openDetail(goal.id);
      }
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }

  protected cadenceUnit(cadence: Goal['cadence']): string {
    return cadence === 'weekly' ? 'week' : 'month';
  }

  protected suggestedLabel(goal: Goal): string | null {
    if (goal.suggested_contribution_minor === null) {
      return null;
    }
    return `Suggested ${formatMoney(goal.suggested_contribution_minor, this.currency())} / ${this.cadenceUnit(goal.cadence)}`;
  }

  protected editContribution(contribution: GoalContribution): void {
    this.editingContributionId.set(contribution.id);
    this.contributionError.set(null);
    this.contributionForm.reset({
      amount: majorFromMinor(contribution.amount_minor, this.currency()),
      contributed_on: contribution.contributed_on,
      note: contribution.note ?? '',
    });
    this.contributionFormOpen.set(true);
  }

  protected cancelContribution(): void {
    if (this.contributionSaving()) {
      return;
    }
    this.contributionFormOpen.set(false);
    this.editingContributionId.set(null);
  }

  protected async submitContribution(): Promise<void> {
    const goal = this.detail();
    if (!goal) {
      return;
    }
    this.contributionError.set(null);
    if (this.contributionForm.invalid) {
      this.contributionForm.markAllAsTouched();
      return;
    }
    const value = this.contributionForm.getRawValue();
    const amount = minorFromInput(value.amount, this.currency());
    if (amount === null || amount < 1) {
      this.contributionError.set('Enter an amount greater than zero.');
      return;
    }
    const payload = {
      amount_minor: amount,
      contributed_on: value.contributed_on,
      note: value.note.trim() ? value.note.trim() : null,
    };

    this.contributionSaving.set(true);
    try {
      const editingId = this.editingContributionId();
      if (editingId) {
        await firstValueFrom(this.api.updateContribution(goal.id, editingId, payload));
        this.toast.success('Contribution updated.');
      } else {
        await firstValueFrom(this.api.addContribution(goal.id, payload));
        this.toast.success('Contribution logged.');
      }
      this.contributionFormOpen.set(false);
      this.editingContributionId.set(null);
      await this.openDetail(goal.id);
      await this.load();
    } catch (error) {
      this.contributionError.set(ApiError.from(error).message);
    } finally {
      this.contributionSaving.set(false);
    }
  }

  protected async deleteContribution(contribution: GoalContribution): Promise<void> {
    const goal = this.detail();
    if (!goal) {
      return;
    }
    if (
      !window.confirm(
        `Remove the ${formatMoney(contribution.amount_minor, this.currency())} contribution from ${formatDate(contribution.contributed_on)}?`,
      )
    ) {
      return;
    }
    this.contributionDeleting.set(contribution.id);
    try {
      await firstValueFrom(this.api.deleteContribution(goal.id, contribution.id));
      this.toast.success('Contribution removed.');
      await this.openDetail(goal.id);
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.contributionDeleting.set(null);
    }
  }

  protected statusLabel(status: GoalState): string {
    if (status === 'achieved') {
      return 'Achieved';
    }
    if (status === 'archived') {
      return 'Archived';
    }
    return 'Active';
  }

  protected paceLabel(pace: GoalPace): string {
    switch (pace) {
      case 'on_track':
        return 'On track';
      case 'behind':
        return 'Behind';
      case 'achieved':
        return 'Goal reached';
      default:
        return 'No deadline';
    }
  }

  protected paceTone(pace: GoalPace): string {
    switch (pace) {
      case 'on_track':
      case 'achieved':
        return 'bg-positive-soft text-positive';
      case 'behind':
        return 'bg-warning/10 text-warning';
      default:
        return 'bg-surface-muted text-ink-muted';
    }
  }

  protected ringOffset(goal: Goal): number {
    return RING_CIRCUMFERENCE * (1 - goal.progress);
  }

  protected ringCircumference(): number {
    return RING_CIRCUMFERENCE;
  }

  protected progressPercent(goal: Goal): number {
    return Math.round(goal.progress * 100);
  }

  protected targetPlaceholder(): string {
    return currencyFractionDigits(this.currency()) > 0 ? '4500.00' : '4500';
  }
}
