import { Injectable, signal } from '@angular/core';

export type ToastTone = 'success' | 'error';

export interface ToastAction {
  label: string;
  run: () => void;
}

export interface Toast {
  id: number;
  message: string;
  tone: ToastTone;
  action?: ToastAction;
}

@Injectable({ providedIn: 'root' })
export class ToastService {
  private readonly _toasts = signal<Toast[]>([]);
  private nextId = 1;

  readonly toasts = this._toasts.asReadonly();

  success(message: string, action?: ToastAction): void {
    this.push(message, 'success', action);
  }

  error(message: string): void {
    this.push(message, 'error');
  }

  dismiss(id: number): void {
    this._toasts.update((toasts) => toasts.filter((toast) => toast.id !== id));
  }

  private push(message: string, tone: ToastTone, action?: ToastAction): void {
    const id = this.nextId++;
    this._toasts.update((toasts) => [...toasts, { id, message, tone, action }]);
    const duration = tone === 'error' ? 6000 : action ? 10_000 : 3500;
    setTimeout(() => this.dismiss(id), duration);
  }
}
