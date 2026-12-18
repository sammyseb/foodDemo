import { deleteConversation, listConversations, saveConversation } from '@/services/api/conversations';
import { useEffect } from 'react';
import { useChatStore } from './stores/chatStore';

/**
 * Saved chats live on the server, so they follow the account to any browser.
 * The browser keeps a copy so pages show instantly and chats survive a
 * failed save; the newer copy wins when they're merged.
 */

export async function syncConversations(userId: string): Promise<void> {
  const fromServer = await listConversations();
  const toUpload = useChatStore.getState().mergeConversations(userId, fromServer);
  await Promise.all(toUpload.map((c) => saveConversation(c).catch((e) => console.error('Saving chat failed:', e))));
}

export async function saveToServer(conversationId: string): Promise<void> {
  const conversation = useChatStore.getState().conversations[conversationId];
  if (!conversation || conversation.messages.length === 0) return;
  try {
    await saveConversation(conversation);
  } catch (e) {
    // Kept in this browser; uploaded at the next sync.
    console.error('Saving chat failed:', e);
  }
}

export async function removeConversation(conversationId: string): Promise<void> {
  useChatStore.getState().deleteConversation(conversationId);
  try {
    await deleteConversation(conversationId);
  } catch (e) {
    console.error('Deleting chat on the server failed:', e);
  }
}

/** Load the signed-in user's saved chats from the server. */
export function useConversationSync(userId: string | undefined): void {
  useEffect(() => {
    if (!userId) return;
    syncConversations(userId).catch((e) => console.error('Loading saved chats failed:', e));
  }, [userId]);
}
