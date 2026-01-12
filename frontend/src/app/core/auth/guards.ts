import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthStore } from './auth-store';
import { SessionStore } from './session-store';

export const authGuard: CanActivateFn = async (_route, state) => {
  const router = inject(Router);
  const auth = inject(AuthStore);
  const session = inject(SessionStore);

  await auth.bootstrap();
  if (session.isAuthenticated()) {
    return true;
  }
  return router.createUrlTree(['/login'], { queryParams: { returnUrl: state.url } });
};

export const guestGuard: CanActivateFn = async () => {
  const router = inject(Router);
  const auth = inject(AuthStore);
  const session = inject(SessionStore);

  await auth.bootstrap();
  return session.isAuthenticated() ? router.createUrlTree(['/']) : true;
};
