import { useAuthStore } from '@/features/auth/stores/authStore';
import { streamChatMessage, UnauthorizedError } from '@/services/api/chat';
import { useChatStore } from './stores/chatStore';

const ERROR_REPLY = 'Sorry, something went wrong. Please try again.';

/**
 * Send a message in a conversation and stream the reply into it.
 * The conversation's id is used as the server session ID, so the assistant
 * keeps the context of earlier messages.
 */
export async function sendMessage(conversationId: string, text: string): Promise<void> {
  const store = useChatStore.getState();
  if (store.pendingId) return;

  store.setError(null);
  store.addMessage(conversationId, { role: 'user', content: text });
  // Empty assistant message, filled in as the reply streams in
  store.addMessage(conversationId, { role: 'assistant', content: '' });
  store.setPending(conversationId);

  let reply = '';
  try {
    await streamChatMessage({ message: text, session_id: conversationId }, (event) => {
      const chat = useChatStore.getState();
      if (event.type === 'restaurants') {
        chat.updateLastMessage(conversationId, { restaurants: event.data });
      } else if (event.type === 'content') {
        reply += event.text;
        chat.updateLastMessage(conversationId, { content: reply });
      } else if (event.type === 'error') {
        chat.setError(event.error);
      }
    });
    if (!reply) {
      useChatStore.getState().updateLastMessage(conversationId, {
        content: useChatStore.getState().error || ERROR_REPLY,
      });
    }
  } catch (error) {
    console.error('Chat error:', error);
    if (error instanceof UnauthorizedError) {
      useAuthStore.getState().logout();
      return;
    }
    useChatStore.getState().setError(error instanceof Error ? error.message : 'Failed to send message');
    if (!reply) useChatStore.getState().updateLastMessage(conversationId, { content: ERROR_REPLY });
  } finally {
    useChatStore.getState().setPending(null);
  }
}
