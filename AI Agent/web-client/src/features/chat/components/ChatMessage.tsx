import { RestaurantList } from '@/features/restaurant/components';
import type { ChatMessage as ChatMessageType } from '@/shared/types';
import { cn, formatTime } from '@/shared/utils';
import { Bot, User } from 'lucide-react';
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface ChatMessageProps {
  message: ChatMessageType;
}

// Links open in a new tab; other elements get compact chat styling.
const markdownComponents: Components = {
  a: ({ children, href }) => (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-primary-700 underline hover:text-primary-800">
      {children}
    </a>
  ),
  p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="mb-2 list-disc space-y-1 pl-5 last:mb-0">{children}</ul>,
  ol: ({ children }) => <ol className="mb-2 list-decimal space-y-1 pl-5 last:mb-0">{children}</ol>,
  h1: ({ children }) => <p className="mb-2 font-semibold">{children}</p>,
  h2: ({ children }) => <p className="mb-2 font-semibold">{children}</p>,
  h3: ({ children }) => <p className="mb-2 font-semibold">{children}</p>,
  code: ({ children }) => <code className="rounded bg-gray-100 px-1 text-[0.85em]">{children}</code>,
};

export function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === 'user';
  const restaurants = message.restaurants ?? [];

  return (
    <div className={cn('flex gap-3', isUser ? 'flex-row-reverse' : 'flex-row')}>
      {/* Avatar */}
      <div
        className={cn(
          'flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full',
          isUser ? 'bg-primary-100' : 'bg-gray-100'
        )}
      >
        {isUser ? <User className="h-5 w-5 text-primary-600" /> : <Bot className="h-5 w-5 text-gray-600" />}
      </div>

      {/* Content */}
      <div className={cn('flex min-w-0 flex-col', isUser ? 'max-w-[70%] items-end' : 'w-full max-w-4xl items-start')}>
        {message.content && (
          <div
            className={cn(
              'rounded-2xl px-4 py-2 text-sm',
              isUser
                ? 'whitespace-pre-wrap rounded-br-md bg-primary-600 text-white'
                : 'rounded-bl-md border border-gray-200 bg-white text-gray-800'
            )}
          >
            {isUser ? (
              message.content
            ) : (
              <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
                {message.content}
              </ReactMarkdown>
            )}
          </div>
        )}

        {restaurants.length > 0 && <RestaurantList restaurants={restaurants} className="mt-3 w-full" />}

        <span className="mt-1 text-xs text-gray-400">{formatTime(message.timestamp)}</span>
      </div>
    </div>
  );
}
