import { describe, expect, it } from 'vitest';
import { SessionStore } from './session-store';
import { User } from '../models';

const user: User = {
  id: '00000000-0000-0000-0000-000000000001',
  email: 'maya@example.com',
  display_name: 'Maya Chen',
  base_currency: 'USD',
  timezone: 'UTC',
  has_financial_data: false,
  created_at: '2026-01-01T00:00:00Z',
};

describe('SessionStore', () => {
  it('starts from an unknown state', () => {
    const store = new SessionStore();

    expect(store.status()).toBe('unknown');
    expect(store.isAuthenticated()).toBe(false);
    expect(store.accessToken()).toBeNull();
  });

  it('holds the user and token in memory after sign-in', () => {
    const store = new SessionStore();

    store.start(user, 'token-123');

    expect(store.status()).toBe('authenticated');
    expect(store.isAuthenticated()).toBe(true);
    expect(store.user()).toEqual(user);
    expect(store.accessToken()).toBe('token-123');
  });

  it('clears everything on sign-out', () => {
    const store = new SessionStore();
    store.start(user, 'token-123');

    store.clear();

    expect(store.status()).toBe('anonymous');
    expect(store.user()).toBeNull();
    expect(store.accessToken()).toBeNull();
  });
});
