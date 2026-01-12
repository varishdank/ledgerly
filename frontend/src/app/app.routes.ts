import { Routes } from '@angular/router';
import { authGuard, guestGuard } from './core/auth/guards';

export const routes: Routes = [
  {
    path: '',
    canActivate: [authGuard],
    loadComponent: () => import('./layout/app-shell').then((module) => module.AppShell),
    children: [
      {
        path: '',
        title: 'Overview · Ledgerly',
        loadComponent: () =>
          import('./features/dashboard/overview-page').then((module) => module.OverviewPage),
      },
      {
        path: 'settings',
        title: 'Settings · Ledgerly',
        loadComponent: () =>
          import('./features/settings/settings-page').then((module) => module.SettingsPage),
      },
    ],
  },
  {
    path: 'login',
    title: 'Sign in · Ledgerly',
    canActivate: [guestGuard],
    loadComponent: () => import('./features/auth/login-page').then((module) => module.LoginPage),
  },
  {
    path: 'register',
    title: 'Create account · Ledgerly',
    canActivate: [guestGuard],
    loadComponent: () =>
      import('./features/auth/register-page').then((module) => module.RegisterPage),
  },
  {
    path: '**',
    title: 'Not found · Ledgerly',
    loadComponent: () => import('./features/not-found-page').then((module) => module.NotFoundPage),
  },
];
