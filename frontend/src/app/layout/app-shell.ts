import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthStore } from '../core/auth/auth-store';
import { ThemeService } from '../core/theme.service';
import { ToastHost } from './toast-host';

interface NavItem {
  label: string;
  path: string;
  exact: boolean;
  icon:
    | 'home'
    | 'transactions'
    | 'analytics'
    | 'budgets'
    | 'goals'
    | 'accounts'
    | 'categories'
    | 'import'
    | 'settings';
}

@Component({
  selector: 'app-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, ToastHost],
  templateUrl: './app-shell.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AppShell {
  protected readonly auth = inject(AuthStore);
  protected readonly theme = inject(ThemeService);
  protected readonly menuOpen = signal(false);

  protected readonly navItems: NavItem[] = [
    { label: 'Overview', path: '/', exact: true, icon: 'home' },
    { label: 'Transactions', path: '/transactions', exact: false, icon: 'transactions' },
    { label: 'Analytics', path: '/analytics', exact: false, icon: 'analytics' },
    { label: 'Budgets', path: '/budgets', exact: false, icon: 'budgets' },
    { label: 'Goals', path: '/goals', exact: false, icon: 'goals' },
    { label: 'Import', path: '/import', exact: false, icon: 'import' },
    { label: 'Accounts', path: '/accounts', exact: false, icon: 'accounts' },
    { label: 'Categories', path: '/categories', exact: false, icon: 'categories' },
    { label: 'Settings', path: '/settings', exact: false, icon: 'settings' },
  ];

  protected readonly user = this.auth.user;
  protected readonly initials = computed(() => {
    const name = this.user()?.display_name?.trim();
    if (!name) {
      return '?';
    }
    return name
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? '')
      .join('');
  });

  protected closeMenu(): void {
    this.menuOpen.set(false);
  }

  protected async signOut(): Promise<void> {
    this.closeMenu();
    await this.auth.logout();
  }
}
