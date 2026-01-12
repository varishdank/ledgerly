import { Injectable, computed, signal } from '@angular/core';
import { User } from '../models';

export type SessionStatus = 'unknown' | 'authenticated' | 'anonymous';

/**
 * In-memory session state. The access token deliberately never touches
 * localStorage/sessionStorage: a reload re-establishes it from the HttpOnly
 * refresh cookie.
 */
@Injectable({ providedIn: 'root' })
export class SessionStore {
  private readonly _user = signal<User | null>(null);
  private readonly _accessToken = signal<string | null>(null);
  private readonly _status = signal<SessionStatus>('unknown');

  readonly user = this._user.asReadonly();
  readonly accessToken = this._accessToken.asReadonly();
  readonly status = this._status.asReadonly();
  readonly isAuthenticated = computed(() => this._status() === 'authenticated');

  start(user: User, accessToken: string): void {
    this._user.set(user);
    this._accessToken.set(accessToken);
    this._status.set('authenticated');
  }

  setAccessToken(accessToken: string): void {
    this._accessToken.set(accessToken);
  }

  setUser(user: User): void {
    this._user.set(user);
  }

  clear(): void {
    this._user.set(null);
    this._accessToken.set(null);
    this._status.set('anonymous');
  }
}
