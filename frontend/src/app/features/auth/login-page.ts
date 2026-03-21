import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { ApiError } from '../../core/api-error';
import { AuthStore } from '../../core/auth/auth-store';
import { AuthFrame } from './auth-frame';

@Component({
  selector: 'app-login-page',
  imports: [ReactiveFormsModule, RouterLink, AuthFrame],
  templateUrl: './login-page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LoginPage {
  private readonly fb = inject(FormBuilder);
  private readonly auth = inject(AuthStore);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);

  protected readonly loading = signal(false);
  protected readonly showPassword = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly fieldErrors = signal<Record<string, string>>({});

  protected readonly signedOut = this.route.snapshot.queryParamMap.get('signedOut');
  protected readonly deleted = this.route.snapshot.queryParamMap.get('deleted');
  protected readonly expired = this.route.snapshot.queryParamMap.get('reason') === 'expired';

  protected readonly form = this.fb.nonNullable.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required]],
  });

  protected async submit(): Promise<void> {
    this.error.set(null);
    this.fieldErrors.set({});

    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    this.loading.set(true);
    try {
      await this.auth.login(this.form.getRawValue());
      const returnUrl = this.route.snapshot.queryParamMap.get('returnUrl');
      await this.router.navigateByUrl(returnUrl?.startsWith('/') ? returnUrl : '/');
    } catch (error) {
      const apiError = error instanceof ApiError ? error : ApiError.from(error);
      this.error.set(apiError.message);
      this.fieldErrors.set(
        Object.fromEntries(apiError.details.map((detail) => [detail.field, detail.message])),
      );
    } finally {
      this.loading.set(false);
    }
  }

  protected fillDemo(): void {
    this.form.setValue({ email: 'demo@ledgerly.app', password: 'DemoPass123!' });
    this.error.set(null);
  }

  protected togglePassword(): void {
    this.showPassword.update((visible) => !visible);
  }

  protected messageFor(field: 'email' | 'password'): string | null {
    const control = this.form.controls[field];
    if (control.pristine || control.valid) {
      return null;
    }
    if (control.hasError('required')) {
      return field === 'email' ? 'Email is required.' : 'Password is required.';
    }
    if (control.hasError('email')) {
      return 'Enter a valid email address.';
    }
    return null;
  }
}
