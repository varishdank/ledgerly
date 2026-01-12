import { ChangeDetectionStrategy, Component } from '@angular/core';

@Component({
  selector: 'app-auth-frame',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="grid min-h-dvh lg:grid-cols-[1.05fr_1fr]">
      <aside
        class="relative hidden overflow-hidden bg-[#111a33] px-12 py-14 text-slate-100 lg:flex lg:flex-col lg:justify-between"
      >
        <div
          class="pointer-events-none absolute -right-24 -top-24 size-96 rounded-full bg-indigo-500/25 blur-3xl"
          aria-hidden="true"
        ></div>
        <div
          class="pointer-events-none absolute -bottom-32 -left-24 size-96 rounded-full bg-emerald-400/15 blur-3xl"
          aria-hidden="true"
        ></div>

        <div class="relative">
          <div class="flex items-center gap-2.5">
            <span class="grid size-9 place-items-center rounded-lg bg-indigo-500 text-white">
              <svg
                class="size-5"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M4 19V9m5 10V5m5 14v-7m5 7V8" stroke-linecap="round" />
              </svg>
            </span>
            <span class="text-lg font-semibold tracking-tight">Ledgerly</span>
          </div>
        </div>

        <div class="relative max-w-md">
          <p class="text-3xl font-semibold leading-tight tracking-tight">
            Every account, category, and goal in one honest view.
          </p>
          <p class="mt-4 text-sm leading-relaxed text-slate-300">
            Log spending in seconds, watch monthly budgets hold the line, and see exactly where your
            money went — without a spreadsheet in sight.
          </p>

          <div class="mt-10 rounded-2xl border border-white/10 bg-white/5 p-5 backdrop-blur">
            <div class="flex items-center justify-between text-xs text-slate-300">
              <span>Cash flow</span>
              <span class="rounded-full bg-emerald-400/15 px-2 py-0.5 font-medium text-emerald-300">
                +12.4%
              </span>
            </div>
            <svg class="mt-4 h-24 w-full" viewBox="0 0 320 96" fill="none" aria-hidden="true">
              <defs>
                <linearGradient id="auth-area" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#818cf8" stop-opacity="0.45" />
                  <stop offset="100%" stop-color="#818cf8" stop-opacity="0" />
                </linearGradient>
              </defs>
              <path
                d="M0 74C28 68 44 52 68 55s36 14 60 6 40-30 64-31 36 15 58 10 40-19 70-27v83H0z"
                fill="url(#auth-area)"
              />
              <path
                d="M0 74C28 68 44 52 68 55s36 14 60 6 40-30 64-31 36 15 58 10 40-19 70-27"
                stroke="#a5b4fc"
                stroke-width="2.5"
                stroke-linecap="round"
              />
            </svg>
            <div class="mt-2 grid grid-cols-3 gap-3 text-center text-xs text-slate-400">
              <div>
                <p class="text-sm font-semibold text-slate-100">$4,820</p>
                <p>Income</p>
              </div>
              <div>
                <p class="text-sm font-semibold text-slate-100">$2,340</p>
                <p>Spending</p>
              </div>
              <div>
                <p class="text-sm font-semibold text-slate-100">$2,480</p>
                <p>Saved</p>
              </div>
            </div>
          </div>
        </div>

        <p class="relative text-xs text-slate-400">
          Built with FastAPI, PostgreSQL, and Angular. Your data stays yours.
        </p>
      </aside>

      <main class="flex items-center justify-center px-5 py-10 sm:px-8">
        <div class="w-full max-w-sm">
          <div class="mb-8 flex items-center gap-2.5 lg:hidden">
            <span class="grid size-9 place-items-center rounded-lg bg-accent text-white">
              <svg
                class="size-5"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M4 19V9m5 10V5m5 14v-7m5 7V8" stroke-linecap="round" />
              </svg>
            </span>
            <span class="text-lg font-semibold tracking-tight">Ledgerly</span>
          </div>
          <ng-content />
        </div>
      </main>
    </div>
  `,
})
export class AuthFrame {}
