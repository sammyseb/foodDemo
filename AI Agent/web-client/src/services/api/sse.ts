import type { StreamEvent } from '@/shared/types';

/**
 * Incremental parser for a Server-Sent Events stream of `data: <json>` lines.
 *
 * Network reads can split an event anywhere, so partial lines are buffered
 * until the rest arrives. Returns the complete events in each chunk; the
 * `[DONE]` terminator and lines that aren't valid JSON are skipped.
 */
export function createSSEParser() {
  let buffer = '';

  return function parse(chunk: string): StreamEvent[] {
    buffer += chunk;
    const lines = buffer.split('\n');
    buffer = lines.pop() ?? '';

    const events: StreamEvent[] = [];
    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line.startsWith('data:')) continue;
      const data = line.slice('data:'.length).trim();
      if (!data || data === '[DONE]') continue;
      try {
        events.push(JSON.parse(data) as StreamEvent);
      } catch {
        // Skip malformed events
      }
    }
    return events;
  };
}
