import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { from, switchMap, throwError } from 'rxjs';
import { catchError } from 'rxjs/operators';
import { ApiError } from '../api-error';
import { AuthStore } from './auth-store';
import { SessionStore } from './session-store';

/**
 * Attaches the in-memory access token and transparently refreshes it once on a
 * 401. Login/register/refresh are excluded so their failures surface directly
 * (and refresh must not recurse through here). Logout-all is NOT excluded:
 * it requires the bearer token like any other protected endpoint.
 * If the refresh also fails, the session is expired: clear it, redirect to
 * login with a friendly explanation, and never leak the raw API message.
 */
export const authInterceptor: HttpInterceptorFn = (request, next) => {
  const session = inject(SessionStore);
  const auth = inject(AuthStore);

  const isCredentialEndpoint = ['/auth/login', '/auth/register', '/auth/refresh'].some((path) =>
    request.url.includes(path),
  );
  if (isCredentialEndpoint) {
    return next(request);
  }

  const token = session.accessToken();
  const authorized = token
    ? request.clone({ setHeaders: { Authorization: `Bearer ${token}` } })
    : request;

  const sessionExpired = () => {
    void auth.expireSession();
    return throwError(
      () => new ApiError(401, 'session_expired', 'Your session has expired. Please sign in again.'),
    );
  };

  return next(authorized).pipe(
    catchError((error: unknown) => {
      if (!(error instanceof HttpErrorResponse) || error.status !== 401) {
        return throwError(() => error);
      }

      return from(auth.refresh()).pipe(
        switchMap((refreshed) => {
          if (!refreshed) {
            return sessionExpired();
          }
          const renewed = session.accessToken();
          if (!renewed) {
            return sessionExpired();
          }
          return next(request.clone({ setHeaders: { Authorization: `Bearer ${renewed}` } }));
        }),
      );
    }),
  );
};
