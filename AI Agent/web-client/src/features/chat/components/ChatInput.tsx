import { useAuthStore } from '@/features/auth/stores/authStore';
import { Button } from '@/shared/components';
import { cn } from '@/shared/utils';
import { Send } from 'lucide-react';
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { sendMessage } from '../sendMessage';
import { useChatStore } from '../stores/chatStore';

interface ChatInputProps {
  /** The conversation to send into; without one, a new conversation starts. */
  conversationId?: string;
  placeholder?: string;
  className?: string;
  autoFocus?: boolean;
}

/** Start a new conversation with a first message and open it. */
export function useStartChat() {
  const navigate = useNavigate();
  const userId = useAuthStore((s) => s.user?.id);
  return (text: string) => {
    if (!userId || !text.trim() || useChatStore.getState().pendingId) return;
    const id = useChatStore.getState().startConversation(userId, text.trim());
    navigate(`/chat/${id}`);
    void sendMessage(id, text.trim());
  };
}

export function ChatInput({ conversationId, placeholder = 'Ask about restaurants...', className, autoFocus }: ChatInputProps) {
  const [input, setInput] = useState('');
  const busy = useChatStore((s) => s.pendingId !== null);
  const startChat = useStartChat();

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    setInput('');
    if (conversationId) {
      void sendMessage(conversationId, text);
    } else {
      startChat(text);
    }
  };

  return (
    <form onSubmit={handleSubmit} className={cn('flex gap-2', className)}>
      <input
        type="text"
        value={input}
        onChange={(e) => setInput(e.target.value)}
        placeholder={placeholder}
        aria-label="Message"
        autoFocus={autoFocus}
        className="flex-1 rounded-xl border border-gray-300 px-4 py-3 outline-none transition-colors focus:border-primary-500 focus:ring-1 focus:ring-primary-500"
        disabled={busy}
      />
      <Button type="submit" disabled={!input.trim() || busy} className="px-4" aria-label="Send">
        <Send className="h-5 w-5" />
      </Button>
    </form>
  );
}
