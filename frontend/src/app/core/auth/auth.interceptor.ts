import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { from, switchMap, throwError } from 'rxjs';
import { catchError } from 'rxjs/operators';
import { AuthStore } from './auth-store';
import { SessionStore } from './session-store';

/**
 * Attaches the in-memory access token and transparently refreshes it once on a
 * 401. Auth endpoints are excluded so login/refresh failures surface directly.
 */
export const authInterceptor: HttpInterceptorFn = (request, next) => {
  const session = inject(SessionStore);
  const auth = inject(AuthStore);

  if (request.url.includes('/auth/')) {
    return next(request);
  }

  const token = session.accessToken();
  const authorized = token
    ? request.clone({ setHeaders: { Authorization: `Bearer ${token}` } })
    : request;

  return next(authorized).pipe(
    catchError((error: unknown) => {
      if (!(error instanceof HttpErrorResponse) || error.status !== 401) {
        return throwError(() => error);
      }

      return from(auth.refresh()).pipe(
        switchMap((refreshed) => {
          if (!refreshed) {
            return throwError(() => error);
          }
          const renewed = session.accessToken();
          if (!renewed) {
            return throwError(() => error);
          }
          return next(request.clone({ setHeaders: { Authorization: `Bearer ${renewed}` } }));
        }),
      );
    }),
  );
};
