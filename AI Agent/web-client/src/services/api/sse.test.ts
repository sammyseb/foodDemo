import { describe, expect, it } from 'vitest';
import { createSSEParser } from './sse';

describe('createSSEParser', () => {
  it('parses complete events and skips [DONE]', () => {
    const parse = createSSEParser();
    const events = parse(
      'data: {"type":"session_id","session_id":"abc"}\n\n' +
        'data: {"type":"content","text":"Hello"}\n\n' +
        'data: [DONE]\n\n'
    );
    expect(events).toEqual([
      { type: 'session_id', session_id: 'abc' },
      { type: 'content', text: 'Hello' },
    ]);
  });

  it('reassembles an event split across chunks', () => {
    const parse = createSSEParser();
    expect(parse('data: {"type":"con')).toEqual([]);
    expect(parse('tent","text":"Hi"}')).toEqual([]);
    expect(parse('\n\n')).toEqual([{ type: 'content', text: 'Hi' }]);
  });

  it('ignores malformed and non-data lines', () => {
    const parse = createSSEParser();
    expect(parse(': keep-alive\ndata: {oops\ndata: {"type":"error","error":"x"}\n')).toEqual([
      { type: 'error', error: 'x' },
    ]);
  });
});
