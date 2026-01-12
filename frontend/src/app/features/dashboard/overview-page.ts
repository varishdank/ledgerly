import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AuthStore } from '../../core/auth/auth-store';

@Component({
  selector: 'app-overview-page',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="mx-auto max-w-6xl">
      <header class="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p class="text-sm font-medium text-accent">Overview</p>
          <h1 class="mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">
            {{ greeting() }}, {{ firstName() }}
          </h1>
          <p class="mt-1.5 text-sm text-ink-muted">{{ today }}</p>
        </div>
        <span class="badge border border-line bg-surface text-ink-muted">
          <span class="size-1.5 rounded-full bg-accent" aria-hidden="true"></span>
          Phase 1 · identity online
        </span>
      </header>

      <section class="mt-8 grid gap-4 sm:grid-cols-3" aria-label="Monthly totals">
        @for (card of cards; track card.label) {
          <div class="card p-5">
            <p class="text-sm font-medium text-ink-muted">{{ card.label }}</p>
            <p class="mt-2 text-2xl font-semibold tracking-tight text-ink-muted/60">—</p>
            <p class="mt-1 text-xs text-ink-muted">{{ card.caption }}</p>
          </div>
        }
      </section>

      <section class="mt-4 grid gap-4 lg:grid-cols-[1.6fr_1fr]">
        <div class="card flex flex-col items-start p-6 sm:p-8">
          <span
            class="grid size-11 place-items-center rounded-xl bg-accent-soft text-accent-strong"
            aria-hidden="true"
          >
            <svg
              class="size-5.5"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
            >
              <path d="M4 19V9m5 10V5m5 14v-7m5 7V8" stroke-linecap="round" />
            </svg>
          </span>
          <h2 class="mt-4 text-lg font-semibold tracking-tight">Your workspace is ready</h2>
          <p class="mt-1.5 max-w-md text-sm leading-relaxed text-ink-muted">
            Sessions, profile settings, and per-user data isolation are live. Accounts,
            transactions, budgets, and the analytics dashboard are the next slices of the build —
            the database schema and API surface are already in place.
          </p>
          <div class="mt-5 flex flex-wrap gap-2">
            <a routerLink="/settings" class="btn-primary">Review your settings</a>
            <span class="badge border border-line bg-surface-muted text-ink-muted">
              Transaction entry coming next
            </span>
          </div>
        </div>

        <div class="card p-6">
          <h2 class="text-sm font-semibold uppercase tracking-wide text-ink-muted">What is live</h2>
          <ul class="mt-4 space-y-3 text-sm">
            @for (item of live; track item) {
              <li class="flex items-start gap-2.5">
                <span
                  class="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-positive-soft text-positive"
                  aria-hidden="true"
                >
                  <svg
                    class="size-3"
                    viewBox="0 0 16 16"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="2.2"
                  >
                    <path d="M3.5 8.5l3 3 6-7" stroke-linecap="round" stroke-linejoin="round" />
                  </svg>
                </span>
                <span class="text-ink-muted">{{ item }}</span>
              </li>
            }
          </ul>
        </div>
      </section>

      <p class="mt-8 text-xs text-ink-muted">
        Base currency <span class="font-medium text-ink">{{ baseCurrency() }}</span> · seeded with a
        starter category set so the first real entries stay organized.
      </p>
    </div>
  `,
})
export class OverviewPage {
  private readonly auth = inject(AuthStore);

  protected readonly today = new Intl.DateTimeFormat(undefined, {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date());

  protected readonly firstName = computed(
    () => this.auth.user()?.display_name?.split(/\s+/)[0] ?? 'there',
  );

  protected readonly cards = [
    { label: 'Income this month', caption: 'Across all accounts' },
    { label: 'Spending this month', caption: 'Excluding refunds' },
    { label: 'Net cash flow', caption: 'Income minus spending' },
  ];

  protected readonly live = [
    'Email + password registration and login',
    'Short-lived access tokens with rotating refresh sessions',
    'Profile, password, and account deletion controls',
    'Per-user tenant isolation enforced in the database',
    'Dark mode and an accessible, keyboard-first shell',
  ];

  protected readonly greeting = computed(() => {
    const hour = new Date().getHours();
    if (hour < 12) {
      return 'Good morning';
    }
    if (hour < 18) {
      return 'Good afternoon';
    }
    return 'Good evening';
  });

  protected readonly baseCurrency = () => this.auth.user()?.base_currency ?? 'USD';
}
