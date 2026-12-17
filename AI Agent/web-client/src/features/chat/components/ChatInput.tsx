import { useAuthStore } from '@/features/auth/stores/authStore';
import { streamChatMessage, UnauthorizedError } from '@/services/api/chat';
import { Button } from '@/shared/components';
import { Send } from 'lucide-react';
import React, { useState } from 'react';
import { useChatStore } from '../stores/chatStore';

const ERROR_REPLY = 'Sorry, something went wrong. Please try again.';

export function ChatInput() {
  const [input, setInput] = useState('');
  const { addMessage, updateLastMessage, setLoading, setSessionId, sessionId, isLoading } =
    useChatStore();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!input.trim() || useChatStore.getState().isLoading) return;

    const userMessage = input.trim();
    setInput('');
    useChatStore.setState({ error: null });

    addMessage({ role: 'user', content: userMessage });
    // Empty assistant message, filled in as the reply streams in
    addMessage({ role: 'assistant', content: '' });
    setLoading(true);

    let reply = '';
    try {
      await streamChatMessage(
        { message: userMessage, session_id: sessionId || undefined },
        (event) => {
          if (event.type === 'session_id') {
            setSessionId(event.session_id);
          } else if (event.type === 'restaurants') {
            updateLastMessage({ restaurants: event.data });
          } else if (event.type === 'content') {
            reply += event.text;
            updateLastMessage({ content: reply });
          } else if (event.type === 'error') {
            useChatStore.setState({ error: event.error });
          }
        }
      );
      if (!reply) {
        updateLastMessage({ content: useChatStore.getState().error || ERROR_REPLY });
      }
    } catch (error) {
      console.error('Chat error:', error);
      if (error instanceof UnauthorizedError) {
        useAuthStore.getState().logout();
        return;
      }
      const message = error instanceof Error ? error.message : 'Failed to send message';
      useChatStore.setState({ error: message });
      if (!reply) {
        updateLastMessage({ content: ERROR_REPLY });
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="p-4 bg-white border-t border-gray-200">
      <div className="flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about restaurants..."
          className="flex-1 px-4 py-3 rounded-xl border border-gray-300 focus:border-primary-500 focus:ring-1 focus:ring-primary-500 outline-none transition-colors"
          disabled={isLoading}
        />
        <Button type="submit" disabled={!input.trim() || isLoading} className="px-4">
          <Send className="w-5 h-5" />
        </Button>
      </div>
    </form>
  );
}
