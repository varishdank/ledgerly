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
        path: 'transactions',
        title: 'Transactions · Ledgerly',
        loadComponent: () =>
          import('./features/transactions/transactions-page').then(
            (module) => module.TransactionsPage,
          ),
      },
      {
        path: 'analytics',
        title: 'Analytics · Ledgerly',
        loadComponent: () =>
          import('./features/analytics/analytics-page').then((module) => module.AnalyticsPage),
      },
      {
        path: 'budgets',
        title: 'Budgets · Ledgerly',
        loadComponent: () =>
          import('./features/budgets/budgets-page').then((module) => module.BudgetsPage),
      },
      {
        path: 'goals',
        title: 'Goals · Ledgerly',
        loadComponent: () =>
          import('./features/goals/goals-page').then((module) => module.GoalsPage),
      },
      {
        path: 'import',
        title: 'Import · Ledgerly',
        loadComponent: () =>
          import('./features/import/import-page').then((module) => module.ImportPage),
      },
      {
        path: 'accounts',
        title: 'Accounts · Ledgerly',
        loadComponent: () =>
          import('./features/accounts/accounts-page').then((module) => module.AccountsPage),
      },
      {
        path: 'categories',
        title: 'Categories · Ledgerly',
        loadComponent: () =>
          import('./features/categories/categories-page').then((module) => module.CategoriesPage),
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
