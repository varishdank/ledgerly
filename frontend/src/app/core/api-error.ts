import { HttpErrorResponse } from '@angular/common/http';
import { FieldError } from './models';

/** Normalized API failure so components never parse response bodies themselves. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: FieldError[] = [],
    readonly requestId: string | null = null,
  ) {
    super(message);
    this.name = 'ApiError';
  }

  static from(error: unknown): ApiError {
    if (error instanceof ApiError) {
      return error;
    }

    if (error instanceof HttpErrorResponse) {
      const body = error.error;
      if (body && typeof body === 'object' && 'error' in body) {
        const payload = body as {
          error: { code?: string; message?: string; details?: FieldError[]; request_id?: string };
        };
        return new ApiError(
          error.status,
          payload.error.code ?? 'request_failed',
          payload.error.message ?? 'The request could not be completed.',
          payload.error.details ?? [],
          payload.error.request_id ?? null,
        );
      }

      if (error.status === 0) {
        return new ApiError(0, 'network_error', 'Cannot reach the server. Check your connection.');
      }

      return new ApiError(error.status, 'request_failed', 'The request could not be completed.');
    }

    return new ApiError(0, 'unknown_error', 'Something went wrong. Please try again.');
  }

  fieldError(field: string): string | null {
    return this.details.find((detail) => detail.field === field)?.message ?? null;
  }
}
