import { describe, expect, it } from 'vitest';
import {
  formatDelta,
  formatMoney,
  formatPercent,
  minorFromInput,
  monthEndExclusive,
  monthStart,
  shiftMonth,
} from './money';

describe('money helpers', () => {
  it('formats minor units using the currency exponent', () => {
    expect(formatMoney(123_456, 'USD')).toContain('1,234.56');
    expect(formatMoney(-50, 'USD')).toContain('0.50');
    expect(formatMoney(1000, 'JPY')).toContain('1,000');
  });

  it('parses user input into minor units', () => {
    expect(minorFromInput('12.34', 'USD')).toBe(1234);
    expect(minorFromInput('1,234.5', 'USD')).toBe(123450);
    expect(minorFromInput(' 42 ', 'USD')).toBe(4200);
    expect(minorFromInput('', 'USD')).toBeNull();
    expect(minorFromInput('abc', 'USD')).toBeNull();
  });

  it('shifts calendar months across year boundaries', () => {
    expect(shiftMonth('2026-01', -1)).toBe('2025-12');
    expect(shiftMonth('2024-12', 1)).toBe('2025-01');
    expect(shiftMonth('2026-06', 12)).toBe('2027-06');
    expect(shiftMonth('2026-06', -13)).toBe('2025-05');
  });

  it('builds half-open month ranges', () => {
    expect(monthStart('2026-02')).toBe('2026-02-01');
    expect(monthEndExclusive('2026-02')).toBe('2026-03-01');
    expect(monthEndExclusive('2026-12')).toBe('2027-01-01');
  });

  it('renders percentages and deltas with empty states', () => {
    expect(formatPercent(0.945)).toBe('94.5%');
    expect(formatPercent(null)).toBe('—');
    expect(formatDelta(0.125)).toBe('+12.5%');
    expect(formatDelta(-0.5)).toBe('-50.0%');
    expect(formatDelta(null)).toBe('No prior data');
  });
});
