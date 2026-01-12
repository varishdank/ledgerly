import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterLink } from '@angular/router';

@Component({
  selector: 'app-not-found-page',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <main class="grid min-h-dvh place-items-center px-6">
      <div class="max-w-md text-center">
        <p class="text-sm font-semibold text-accent">404</p>
        <h1 class="mt-2 text-2xl font-semibold tracking-tight">This page moved off the books</h1>
        <p class="mt-2 text-sm text-ink-muted">
          The link you followed does not exist. Head back to your overview to keep going.
        </p>
        <a routerLink="/" class="btn-primary mt-6">Back to overview</a>
      </div>
    </main>
  `,
})
export class NotFoundPage {}
