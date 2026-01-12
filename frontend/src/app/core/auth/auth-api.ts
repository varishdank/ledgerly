import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import {
  AccessTokenResponse,
  AuthResponse,
  LoginPayload,
  RegisterPayload,
  UpdateProfilePayload,
  User,
} from '../models';

@Injectable({ providedIn: 'root' })
export class AuthApi {
  private readonly http = inject(HttpClient);

  register(payload: RegisterPayload): Observable<AuthResponse> {
    return this.http.post<AuthResponse>('/api/v1/auth/register', payload);
  }

  login(payload: LoginPayload): Observable<AuthResponse> {
    return this.http.post<AuthResponse>('/api/v1/auth/login', payload);
  }

  refresh(): Observable<AccessTokenResponse> {
    return this.http.post<AccessTokenResponse>('/api/v1/auth/refresh', {});
  }

  logout(): Observable<void> {
    return this.http.post<void>('/api/v1/auth/logout', {});
  }

  logoutAll(): Observable<void> {
    return this.http.post<void>('/api/v1/auth/logout-all', {});
  }

  me(): Observable<User> {
    return this.http.get<User>('/api/v1/users/me');
  }

  updateProfile(payload: UpdateProfilePayload): Observable<User> {
    return this.http.patch<User>('/api/v1/users/me', payload);
  }

  changePassword(currentPassword: string, newPassword: string): Observable<void> {
    return this.http.post<void>('/api/v1/users/me/password', {
      current_password: currentPassword,
      new_password: newPassword,
    });
  }

  deleteAccount(password: string): Observable<void> {
    return this.http.delete<void>('/api/v1/users/me', { body: { password } });
  }
}
