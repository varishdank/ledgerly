import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import {
  AbstractControl,
  FormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { ApiError } from '../../core/api-error';
import { AuthStore } from '../../core/auth/auth-store';
import { ToastService } from '../../core/toast.service';

const CURRENCIES = ['USD', 'EUR', 'GBP', 'CAD', 'AUD', 'JPY', 'CHF', 'SEK', 'INR', 'BRL'];

function passwordsMatch(group: AbstractControl): ValidationErrors | null {
  const next = group.get('new_password')?.value;
  const confirm = group.get('confirm_password')?.value;
  return next === confirm ? null : { mismatch: true };
}

@Component({
  selector: 'app-settings-page',
  imports: [ReactiveFormsModule],
  templateUrl: './settings-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SettingsPage {
  private readonly fb = inject(FormBuilder);
  private readonly auth = inject(AuthStore);
  private readonly toast = inject(ToastService);

  protected readonly user = this.auth.user;
  protected readonly currencies = CURRENCIES;
  protected readonly timezones = this.readTimezones();
  protected readonly currencyLocked = computed(() => this.user()?.has_financial_data ?? false);

  protected readonly savingProfile = signal(false);
  protected readonly profileError = signal<string | null>(null);
  protected readonly fieldErrors = signal<Record<string, string>>({});

  protected readonly changingPassword = signal(false);
  protected readonly passwordError = signal<string | null>(null);
  protected readonly passwordFieldErrors = signal<Record<string, string>>({});

  protected readonly confirmingRevoke = signal(false);
  protected readonly revoking = signal(false);

  protected readonly confirmingDelete = signal(false);
  protected readonly deleting = signal(false);
  protected readonly deleteError = signal<string | null>(null);

  protected readonly profileForm = this.fb.nonNullable.group({
    display_name: [
      this.user()?.display_name ?? '',
      [Validators.required, Validators.maxLength(80)],
    ],
    base_currency: [
      { value: this.user()?.base_currency ?? 'USD', disabled: this.currencyLocked() },
    ],
    timezone: [this.user()?.timezone ?? 'UTC', [Validators.required]],
  });

  protected readonly passwordForm = this.fb.nonNullable.group(
    {
      current_password: ['', [Validators.required]],
      new_password: [
        '',
        [Validators.required, Validators.minLength(10), Validators.maxLength(128)],
      ],
      confirm_password: ['', [Validators.required]],
    },
    { validators: passwordsMatch },
  );

  protected readonly deleteForm = this.fb.nonNullable.group({
    password: ['', [Validators.required]],
  });

  protected async saveProfile(): Promise<void> {
    this.profileError.set(null);
    this.fieldErrors.set({});
    if (this.profileForm.invalid) {
      this.profileForm.markAllAsTouched();
      return;
    }

    this.savingProfile.set(true);
    try {
      const value = this.profileForm.getRawValue();
      await this.auth.updateProfile({
        display_name: value.display_name.trim(),
        timezone: value.timezone,
        ...(this.currencyLocked() ? {} : { base_currency: value.base_currency }),
      });
      this.toast.success('Profile updated.');
    } catch (error) {
      const apiError = error instanceof ApiError ? error : ApiError.from(error);
      this.profileError.set(apiError.message);
      this.fieldErrors.set(
        Object.fromEntries(apiError.details.map((detail) => [detail.field, detail.message])),
      );
    } finally {
      this.savingProfile.set(false);
    }
  }

  protected async changePassword(): Promise<void> {
    this.passwordError.set(null);
    this.passwordFieldErrors.set({});
    if (this.passwordForm.invalid) {
      this.passwordForm.markAllAsTouched();
      if (this.passwordForm.hasError('mismatch')) {
        this.passwordError.set('The new passwords do not match.');
      }
      return;
    }

    this.changingPassword.set(true);
    try {
      const value = this.passwordForm.getRawValue();
      await this.auth.changePassword(value.current_password, value.new_password);
      this.passwordForm.reset();
      this.toast.success('Password updated. Other sessions were signed out.');
    } catch (error) {
      const apiError = error instanceof ApiError ? error : ApiError.from(error);
      this.passwordError.set(apiError.message);
      this.passwordFieldErrors.set(
        Object.fromEntries(apiError.details.map((detail) => [detail.field, detail.message])),
      );
    } finally {
      this.changingPassword.set(false);
    }
  }

  protected async revokeSessions(): Promise<void> {
    this.revoking.set(true);
    try {
      await this.auth.revokeOtherSessions();
    } catch (error) {
      this.toast.error(ApiError.from(error).message);
      this.revoking.set(false);
      this.confirmingRevoke.set(false);
    }
  }

  protected async deleteAccount(): Promise<void> {
    this.deleteError.set(null);
    if (this.deleteForm.invalid) {
      this.deleteForm.markAllAsTouched();
      return;
    }

    this.deleting.set(true);
    try {
      await this.auth.deleteAccount(this.deleteForm.getRawValue().password);
    } catch (error) {
      const apiError = error instanceof ApiError ? error : ApiError.from(error);
      this.deleteError.set(apiError.message);
      this.deleting.set(false);
    }
  }

  protected passwordMismatch(): boolean {
    const confirm = this.passwordForm.controls.confirm_password;
    return (
      confirm.touched &&
      this.passwordForm.hasError('mismatch') &&
      !this.passwordFieldErrors()['confirm_password']
    );
  }

  private readTimezones(): string[] {
    try {
      const supported = (
        Intl as unknown as { supportedValuesOf?: (key: string) => string[] }
      ).supportedValuesOf?.('timeZone');
      if (supported?.length) {
        return supported;
      }
    } catch {
      // Fall through to the curated list.
    }
    return [
      'UTC',
      'America/New_York',
      'America/Chicago',
      'America/Denver',
      'America/Los_Angeles',
      'America/Sao_Paulo',
      'Europe/London',
      'Europe/Berlin',
      'Europe/Madrid',
      'Europe/Paris',
      'Europe/Amsterdam',
      'Africa/Cairo',
      'Africa/Lagos',
      'Asia/Dubai',
      'Asia/Kolkata',
      'Asia/Singapore',
      'Asia/Tokyo',
      'Australia/Sydney',
    ];
  }
}
