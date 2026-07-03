import { Injectable, inject } from '@angular/core';
import { Router } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { ApiError } from '../api-error';
import { LoginPayload, RegisterPayload, UpdateProfilePayload, User } from '../models';
import { AuthApi } from './auth-api';
import { SessionStore } from './session-store';

@Injectable({ providedIn: 'root' })
export class AuthStore {
  private readonly api = inject(AuthApi);
  private readonly session = inject(SessionStore);
  private readonly router = inject(Router);

  private bootstrapped = false;
  private refreshInFlight: Promise<boolean> | null = null;
  private expiryInFlight: Promise<void> | null = null;

  readonly user = this.session.user;

  /**
   * Restore the session after a reload. The refresh cookie is HttpOnly, so this
   * is the only way to know whether the visitor still has a valid session.
   */
  async bootstrap(): Promise<void> {
    if (this.bootstrapped) {
      return;
    }
    this.bootstrapped = true;

    // No hint cookie => no refresh cookie was ever issued (or it was
    // cleared on logout). Skip the doomed refresh call entirely; it
    // would only log a 401 to the console on every fresh visit.
    const hasSessionHint = document.cookie
      .split(';')
      .some((cookie) => cookie.trim().startsWith('ledgerly_session_hint='));
    if (!hasSessionHint) {
      this.session.clear();
      return;
    }

    if (!(await this.refresh())) {
      this.session.clear();
      return;
    }

    try {
      const user = await firstValueFrom(this.api.me());
      this.session.start(user, this.session.accessToken()!);
    } catch {
      this.session.clear();
    }
  }

  async login(payload: LoginPayload): Promise<void> {
    try {
      const response = await firstValueFrom(this.api.login(payload));
      this.session.start(response.user, response.access_token);
    } catch (error) {
      throw ApiError.from(error);
    }
  }

  async register(payload: RegisterPayload): Promise<void> {
    try {
      const response = await firstValueFrom(this.api.register(payload));
      this.session.start(response.user, response.access_token);
    } catch (error) {
      throw ApiError.from(error);
    }
  }

  /** Exchange the refresh cookie for a new access token. Concurrent callers share one request. */
  refresh(): Promise<boolean> {
    if (!this.refreshInFlight) {
      this.refreshInFlight = firstValueFrom(this.api.refresh())
        .then((response) => {
          this.session.setAccessToken(response.access_token);
          return true;
        })
        .catch(() => false)
        .finally(() => {
          this.refreshInFlight = null;
        });
    }
    return this.refreshInFlight;
  }

  /**
   * The server rejected the session and refreshing did not recover it (expired
   * or revoked refresh token). Clear local state and send the user to login
   * with a friendly explanation instead of leaking raw API errors.
   */
  expireSession(): Promise<void> {
    if (!this.expiryInFlight) {
      this.expiryInFlight = this.expireSessionOnce().finally(() => {
        this.expiryInFlight = null;
      });
    }
    return this.expiryInFlight;
  }

  private async expireSessionOnce(): Promise<void> {
    const wasAuthenticated = this.session.isAuthenticated();
    this.session.clear();
    if (!wasAuthenticated) {
      return;
    }
    const currentUrl = this.router.url;
    if (currentUrl.startsWith('/login') || currentUrl.startsWith('/register')) {
      return;
    }
    await this.router.navigate(['/login'], {
      queryParams: { returnUrl: currentUrl, reason: 'expired' },
    });
  }

  async updateProfile(payload: UpdateProfilePayload): Promise<User> {
    try {
      const user = await firstValueFrom(this.api.updateProfile(payload));
      this.session.setUser(user);
      return user;
    } catch (error) {
      throw ApiError.from(error);
    }
  }

  async changePassword(currentPassword: string, newPassword: string): Promise<void> {
    try {
      await firstValueFrom(this.api.changePassword(currentPassword, newPassword));
    } catch (error) {
      throw ApiError.from(error);
    }
  }

  async revokeOtherSessions(): Promise<void> {
    try {
      await firstValueFrom(this.api.logoutAll());
    } catch (error) {
      throw ApiError.from(error);
    }
    // Every refresh token, including this tab's, is now revoked.
    this.session.clear();
    await this.router.navigate(['/login'], { queryParams: { signedOut: 'all' } });
  }

  async logout(): Promise<void> {
    try {
      await firstValueFrom(this.api.logout());
    } catch {
      // Logging out locally is more important than reporting a failed revoke.
    }
    this.session.clear();
    await this.router.navigate(['/login'], { queryParams: { signedOut: '1' } });
  }

  async deleteAccount(password: string): Promise<void> {
    try {
      await firstValueFrom(this.api.deleteAccount(password));
    } catch (error) {
      throw ApiError.from(error);
    }
    this.session.clear();
    await this.router.navigate(['/login'], { queryParams: { deleted: '1' } });
  }
}
