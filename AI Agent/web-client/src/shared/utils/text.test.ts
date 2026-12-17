import { describe, expect, it } from 'vitest';
import { plainPreview, relativeTime } from './text';

describe('plainPreview', () => {
  it('strips Markdown and shortens', () => {
    expect(plainPreview('I found **Pasta Place** - see [the map](https://x.example).')).toBe(
      'I found Pasta Place - see the map.'
    );
    expect(plainPreview('a '.repeat(100), 20)).toHaveLength(20);
  });
});

describe('relativeTime', () => {
  const now = new Date('2026-12-17T15:00:00');
  it('describes recent times', () => {
    expect(relativeTime('2026-12-17T14:59:45', now)).toBe('Just now');
    expect(relativeTime('2026-12-17T14:40:00', now)).toBe('20 min ago');
    expect(relativeTime('2026-12-17T11:00:00', now)).toBe('4 h ago');
    expect(relativeTime('2026-12-16T09:00:00', now)).toBe('Yesterday');
    expect(relativeTime('2026-11-02T09:00:00', now)).toBe('Nov 2');
    expect(relativeTime('2025-11-02T09:00:00', now)).toBe('Nov 2, 2025');
  });
});
