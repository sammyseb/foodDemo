import { CHAT_SUGGESTIONS } from '@/config';
import { Spinner } from '@/shared/components';
import { cn } from '@/shared/utils';
import { SquarePen } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { useChatStore } from '../stores/chatStore';
import { ChatInput, useStartChat } from './ChatInput';
import { ChatMessage } from './ChatMessage';

interface ChatContainerProps {
  /** The conversation to show; without one, an empty new chat. */
  conversationId?: string;
  className?: string;
}

export function ChatContainer({ conversationId, className }: ChatContainerProps) {
  const conversation = useChatStore((s) => (conversationId ? s.conversations[conversationId] : undefined));
  const waiting = useChatStore((s) => conversationId !== undefined && s.pendingId === conversationId);
  const startChat = useStartChat();
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const messages = conversation?.messages ?? [];

  // Scroll down for new messages, and as a reply's text and cards arrive.
  const last = messages[messages.length - 1];
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length, waiting, last?.content, last?.restaurants?.length]);

  return (
    <div className={cn('flex h-full flex-col bg-gray-50', className)}>
      <div className="flex items-center justify-between gap-4 border-b border-gray-200 bg-white px-4 py-3">
        <h1 className="truncate text-lg font-semibold text-gray-900">{conversation?.title ?? 'New chat'}</h1>
        {conversation && (
          <Link
            to="/chat"
            className="flex flex-shrink-0 items-center gap-1.5 text-sm text-gray-600 hover:text-gray-900"
          >
            <SquarePen className="h-4 w-4" aria-hidden />
            New chat
          </Link>
        )}
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto px-4 py-4">
        {messages.length === 0 && (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <p className="mb-1 text-gray-700">Ask me about restaurants anywhere.</p>
            <p className="mb-4 text-sm text-gray-500">Try one of these:</p>
            <div className="flex max-w-xl flex-wrap justify-center gap-2">
              {CHAT_SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => startChat(s)}
                  className="rounded-full border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700 hover:border-primary-400 hover:text-primary-700"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((message) =>
          message.role === 'assistant' && !message.content && !message.restaurants?.length ? null : (
            <ChatMessage key={message.id} message={message} />
          )
        )}

        {waiting && (
          <div className="flex items-center gap-2 text-gray-500">
            <Spinner size="sm" />
            <span className="text-sm">Thinking...</span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      <div className="border-t border-gray-200 bg-white p-4">
        <ChatInput conversationId={conversation?.id} autoFocus />
      </div>
    </div>
  );
}
