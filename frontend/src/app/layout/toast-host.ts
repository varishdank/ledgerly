import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { ToastAction, ToastService } from '../core/toast.service';

@Component({
  selector: 'app-toast-host',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div
      class="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4 sm:bottom-6"
      aria-live="polite"
      aria-atomic="false"
    >
      @for (toast of toastService.toasts(); track toast.id) {
        <div
          class="pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-xl border px-4 py-3 text-sm shadow-lg"
          [class]="
            toast.tone === 'success'
              ? 'border-positive/30 bg-positive-soft text-positive'
              : 'border-negative/30 bg-negative-soft text-negative'
          "
        >
          <span class="mt-0.5 size-2 shrink-0 rounded-full bg-current" aria-hidden="true"></span>
          <p class="flex-1 font-medium">{{ toast.message }}</p>
          @if (toast.action; as action) {
            <button
              type="button"
              class="rounded px-1 text-sm font-semibold underline underline-offset-2 hover:no-underline"
              (click)="runAction(toast.id, action)"
            >
              {{ action.label }}
            </button>
          }
          <button
            type="button"
            class="rounded p-0.5 text-current/70 hover:text-current"
            aria-label="Dismiss notification"
            (click)="toastService.dismiss(toast.id)"
          >
            <svg
              class="size-4"
              viewBox="0 0 20 20"
              fill="none"
              stroke="currentColor"
              stroke-width="1.7"
            >
              <path d="M5 5l10 10M15 5L5 15" stroke-linecap="round" />
            </svg>
          </button>
        </div>
      }
    </div>
  `,
})
export class ToastHost {
  protected readonly toastService = inject(ToastService);

  protected runAction(id: number, action: ToastAction): void {
    this.toastService.dismiss(id);
    action.run();
  }
}
