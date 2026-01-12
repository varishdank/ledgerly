import { HttpErrorResponse } from '@angular/common/http';
import { describe, expect, it } from 'vitest';
import { ApiError } from './api-error';

describe('ApiError', () => {
  it('normalizes the API error envelope', () => {
    const response = new HttpErrorResponse({
      status: 409,
      error: {
        error: {
          code: 'email_taken',
          message: 'An account with this email already exists.',
          details: [{ field: 'email', code: 'taken', message: 'Already registered' }],
          request_id: 'req-123',
        },
      },
    });

    const error = ApiError.from(response);

    expect(error.status).toBe(409);
    expect(error.code).toBe('email_taken');
    expect(error.requestId).toBe('req-123');
    expect(error.fieldError('email')).toBe('Already registered');
    expect(error.fieldError('password')).toBeNull();
  });

  it('reports unreachable servers distinctly', () => {
    const error = ApiError.from(new HttpErrorResponse({ status: 0 }));

    expect(error.code).toBe('network_error');
    expect(error.message).toContain('Cannot reach the server');
  });

  it('passes through an existing ApiError instance', () => {
    const original = new ApiError(400, 'bad_request', 'Nope');

    expect(ApiError.from(original)).toBe(original);
  });
});
