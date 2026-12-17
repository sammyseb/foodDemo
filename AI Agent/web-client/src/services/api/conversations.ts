import { API_ENDPOINTS } from '@/config';
import type { Conversation } from '@/shared/types';
import { request } from './client';

/** A conversation as the server stores it (the owner is implied by the login). */
export type StoredConversation = Omit<Conversation, 'ownerId'>;

export async function listConversations(): Promise<StoredConversation[]> {
  const body = await request<{ conversations: StoredConversation[] }>({
    method: 'GET',
    url: API_ENDPOINTS.CONVERSATIONS,
  });
  return body.conversations;
}

export async function saveConversation(conversation: Conversation): Promise<void> {
  const { id, title, messages, createdAt, updatedAt } = conversation;
  await request({
    method: 'PUT',
    url: `${API_ENDPOINTS.CONVERSATIONS}/${encodeURIComponent(id)}`,
    data: {
      title,
      createdAt,
      updatedAt,
      messages: messages.map((m) => ({
        ...m,
        timestamp: typeof m.timestamp === 'string' ? m.timestamp : m.timestamp.toISOString(),
      })),
    },
  });
}

export async function deleteConversation(id: string): Promise<void> {
  await request({ method: 'DELETE', url: `${API_ENDPOINTS.CONVERSATIONS}/${encodeURIComponent(id)}` });
}
