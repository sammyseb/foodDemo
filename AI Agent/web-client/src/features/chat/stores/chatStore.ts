import type { ChatMessage, Conversation } from '@/shared/types';
import { create } from 'zustand';
import { persist } from 'zustand/middleware';

/** Keep at most this many conversations per user in the browser. */
const MAX_CONVERSATIONS = 50;

interface ChatState {
  conversations: Record<string, Conversation>;
  /** The conversation currently waiting for a reply, if any */
  pendingId: string | null;
  error: string | null;

  startConversation: (ownerId: string, firstMessage: string) => string;
  addMessage: (conversationId: string, message: Omit<ChatMessage, 'id' | 'timestamp'>) => void;
  updateLastMessage: (conversationId: string, updates: Partial<ChatMessage>) => void;
  deleteConversation: (conversationId: string) => void;
  setPending: (conversationId: string | null) => void;
  setError: (error: string | null) => void;
}

function titleFrom(text: string): string {
  const oneLine = text.replace(/\s+/g, ' ').trim();
  return oneLine.length > 60 ? `${oneLine.slice(0, 57)}...` : oneLine || 'New chat';
}

function touch(conversation: Conversation, messages: ChatMessage[]): Conversation {
  return { ...conversation, messages, updatedAt: new Date().toISOString() };
}

export const useChatStore = create<ChatState>()(
  persist(
    (set) => ({
      conversations: {},
      pendingId: null,
      error: null,

      startConversation: (ownerId, firstMessage) => {
        const id = crypto.randomUUID();
        const now = new Date().toISOString();
        set((state) => {
          // Drop this user's oldest conversations beyond the limit.
          const mine = conversationsOf(state.conversations, ownerId);
          const conversations = { ...state.conversations };
          for (const old of mine.slice(MAX_CONVERSATIONS - 1)) delete conversations[old.id];
          conversations[id] = { id, ownerId, title: titleFrom(firstMessage), messages: [], createdAt: now, updatedAt: now };
          return { conversations };
        });
        return id;
      },

      addMessage: (conversationId, message) =>
        set((state) => {
          const conversation = state.conversations[conversationId];
          if (!conversation) return state;
          const full: ChatMessage = { ...message, id: crypto.randomUUID(), timestamp: new Date().toISOString() };
          return {
            conversations: {
              ...state.conversations,
              [conversationId]: touch(conversation, [...conversation.messages, full]),
            },
          };
        }),

      updateLastMessage: (conversationId, updates) =>
        set((state) => {
          const conversation = state.conversations[conversationId];
          if (!conversation || conversation.messages.length === 0) return state;
          const messages = conversation.messages.map((m, i) =>
            i === conversation.messages.length - 1 ? { ...m, ...updates } : m
          );
          return { conversations: { ...state.conversations, [conversationId]: touch(conversation, messages) } };
        }),

      deleteConversation: (conversationId) =>
        set((state) => {
          const conversations = { ...state.conversations };
          delete conversations[conversationId];
          return { conversations };
        }),

      setPending: (pendingId) => set({ pendingId }),
      setError: (error) => set({ error }),
    }),
    {
      name: 'chat-storage',
      version: 2,
      // Earlier versions kept no conversations; start fresh.
      migrate: () => ({ conversations: {} }) as unknown as ChatState,
      partialize: (state) => ({ conversations: state.conversations }),
    }
  )
);

/** A user's conversations, most recently updated first. */
export function conversationsOf(
  conversations: Record<string, Conversation>,
  ownerId: string | undefined
): Conversation[] {
  if (!ownerId) return [];
  return Object.values(conversations)
    .filter((c) => c.ownerId === ownerId)
    .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
}
