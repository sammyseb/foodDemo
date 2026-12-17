import { API_ENDPOINTS, API_URL } from '@/config';
import type { ChatRequest, ChatResponse, StreamEvent } from '@/shared/types';
import { createSSEParser } from './sse';

/** Thrown when the API rejects the saved login token. */
export class UnauthorizedError extends Error {
  constructor() {
    super('Your session has expired. Please sign in again.');
    this.name = 'UnauthorizedError';
  }
}

function authHeaders(): HeadersInit {
  return {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${localStorage.getItem('auth_token') ?? ''}`,
  };
}

/** The API refused the request and said why (e.g. the daily message limit). */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

async function checkResponse(response: Response, action: string): Promise<void> {
  if (response.status === 401 || response.status === 403) {
    throw new UnauthorizedError();
  }
  if (!response.ok) {
    const detail = await response
      .json()
      .then((body) => (typeof body?.detail === 'string' ? body.detail : undefined))
      .catch(() => undefined);
    if (detail && response.status === 429) throw new ApiError(detail, response.status);
    throw new Error(`Failed to ${action} (HTTP ${response.status})`);
  }
}

export async function sendChatMessage(request: ChatRequest): Promise<ChatResponse> {
  const response = await fetch(`${API_URL}${API_ENDPOINTS.CHAT}`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify(request),
  });
  await checkResponse(response, 'send message');
  return response.json();
}

/**
 * Send a message and call `onEvent` for each event the assistant streams back
 * (see `StreamEvent`). Resolves when the stream ends; throws on HTTP errors
 * and on a dropped connection.
 */
export async function streamChatMessage(
  request: ChatRequest,
  onEvent: (event: StreamEvent) => void
): Promise<void> {
  const response = await fetch(`${API_URL}${API_ENDPOINTS.CHAT_STREAM}`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify(request),
  });
  await checkResponse(response, 'send message');

  if (!response.body) {
    throw new Error('Response body is null');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const parse = createSSEParser();

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    for (const event of parse(decoder.decode(value, { stream: true }))) {
      onEvent(event);
    }
  }
  for (const event of parse(decoder.decode() + '\n')) {
    onEvent(event);
  }
}
