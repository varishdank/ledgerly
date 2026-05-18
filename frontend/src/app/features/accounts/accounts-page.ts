import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { ApiError } from '../../core/api-error';
import { AuthStore } from '../../core/auth/auth-store';
import { FinanceApi } from '../../core/finance-api';
import { currencyFractionDigits, formatMoney, minorFromInput } from '../../core/money';
import { Account, AccountType } from '../../core/models';
import { ToastService } from '../../core/toast.service';

const ACCOUNT_TYPES: { value: AccountType; label: string; hint: string }[] = [
  { value: 'checking', label: 'Checking', hint: 'Everyday spending account' },
  { value: 'savings', label: 'Savings', hint: 'Money set aside' },
  { value: 'cash', label: 'Cash', hint: 'Physical wallet' },
  { value: 'credit_card', label: 'Credit card', hint: 'Spending on credit' },
];

const PALETTE = ['#4F46E5', '#0EA5E9', '#10B981', '#F59E0B', '#F43F5E', '#8B5CF6', '#64748B'];

@Component({
  selector: 'app-accounts-page',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './accounts-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AccountsPage {
  private readonly api = inject(FinanceApi);
  private readonly auth = inject(AuthStore);
  private readonly toast = inject(ToastService);
  private readonly fb = inject(FormBuilder);

  protected readonly accounts = signal<Account[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly showArchived = signal(false);

  protected readonly formOpen = signal(false);
  protected readonly editingId = signal<string | null>(null);
  protected readonly saving = signal(false);
  protected readonly formError = signal<string | null>(null);
  protected readonly fieldErrors = signal<Record<string, string>>({});
  protected readonly deleting = signal<string | null>(null);

  protected readonly types = ACCOUNT_TYPES;
  protected readonly palette = PALETTE;
  protected readonly formatMoney = formatMoney;
  protected readonly accountTypes = ACCOUNT_TYPES;

  protected readonly currency = computed(() => this.auth.user()?.base_currency ?? 'USD');
  protected readonly activeAccounts = computed(() => this.accounts().filter((a) => !a.is_archived));
  protected readonly archivedAccounts = computed(() =>
    this.accounts().filter((a) => a.is_archived),
  );
  protected readonly totalBalance = computed(() =>
    this.activeAccounts().reduce((sum, account) => sum + account.balance_minor, 0),
  );

  protected readonly form = this.fb.nonNullable.group({
    name: this.fb.nonNullable.control('', [Validators.required, Validators.maxLength(80)]),
    type: this.fb.nonNullable.control<AccountType>('checking'),
    opening_balance: this.fb.nonNullable.control(''),
    color: this.fb.nonNullable.control<string>(PALETTE[0]),
  });

  constructor() {
    void this.load();
  }

  protected async load(): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    try {
      this.accounts.set(await firstValueFrom(this.api.accounts(true)));
    } catch (error) {
      this.error.set(ApiError.from(error).message);
    } finally {
      this.loading.set(false);
    }
  }

  protected typeLabel(type: AccountType): string {
    return ACCOUNT_TYPES.find((entry) => entry.value === type)?.label ?? type;
  }

  protected balanceLabel(account: Account): string {
    if (account.type === 'credit_card' && account.balance_minor < 0) {
      return `Owed ${formatMoney(-account.balance_minor, account.currency)}`;
    }
    return formatMoney(account.balance_minor, account.currency);
  }

  protected typeHint(type: AccountType): string {
    return ACCOUNT_TYPES.find((entry) => entry.value === type)?.hint ?? '';
  }

  protected openCreate(): void {
    this.editingId.set(null);
    this.form.reset({
      name: '',
      type: 'checking',
      opening_balance: '',
      color: PALETTE[0],
    });
    this.formError.set(null);
    this.fieldErrors.set({});
    this.formOpen.set(true);
  }

  protected openEdit(account: Account): void {
    this.editingId.set(account.id);
    const digits = this.currencyDigits();
    this.form.reset({
      name: account.name,
      type: account.type,
      opening_balance: (account.opening_balance_minor / 10 ** digits).toFixed(digits),
      color: account.color ?? PALETTE[0],
    });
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

  protected setColor(color: string): void {
    this.form.controls.color.setValue(color);
  }

  protected fieldError(field: string): string | null {
    return this.fieldErrors()[field] ?? null;
  }

  protected async submit(): Promise<void> {
    this.formError.set(null);
    this.fieldErrors.set({});
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const value = this.form.getRawValue();
    this.saving.set(true);
    try {
      const editingId = this.editingId();
      if (editingId) {
        await firstValueFrom(
          this.api.updateAccount(editingId, {
            name: value.name.trim(),
            type: value.type,
            color: value.color,
          }),
        );
        this.toast.success('Account updated.');
      } else {
        const opening = value.opening_balance.trim()
          ? minorFromInput(value.opening_balance, this.currency())
          : 0;
        if (opening === null) {
          this.fieldErrors.set({ opening_balance: 'Enter a valid amount.' });
          return;
        }
        await firstValueFrom(
          this.api.createAccount({
            name: value.name.trim(),
            type: value.type,
            opening_balance_minor: opening,
            color: value.color,
          }),
        );
        this.toast.success('Account created.');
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

  protected async toggleArchive(account: Account): Promise<void> {
    try {
      if (account.is_archived) {
        await firstValueFrom(this.api.unarchiveAccount(account.id));
        this.toast.success(`${account.name} restored.`);
      } else {
        await firstValueFrom(this.api.archiveAccount(account.id));
        this.toast.success(`${account.name} archived.`);
      }
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    }
  }

  protected async remove(account: Account): Promise<void> {
    if (
      !window.confirm(
        `Delete "${account.name}"? This permanently removes an account with no transactions.`,
      )
    ) {
      return;
    }
    this.deleting.set(account.id);
    try {
      await firstValueFrom(this.api.deleteAccount(account.id));
      this.toast.success('Account deleted.');
      await this.load();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
    } finally {
      this.deleting.set(null);
    }
  }

  protected accountInitial(account: Account): string {
    return account.name.trim().charAt(0).toUpperCase() || '?';
  }

  private currencyDigits(): number {
    return currencyFractionDigits(this.currency());
  }
}
