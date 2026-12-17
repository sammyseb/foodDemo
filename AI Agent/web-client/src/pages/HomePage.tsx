import { CHAT_SUGGESTIONS, CUISINES } from '@/config';
import { useAuthStore } from '@/features/auth/stores/authStore';
import { ChatInput, useStartChat } from '@/features/chat/components';
import { conversationsOf, useChatStore } from '@/features/chat/stores/chatStore';
import { plainPreview, relativeTime } from '@/shared/utils/text';
import { ArrowRight, MessageCircle } from 'lucide-react';
import { useMemo } from 'react';
import { Link } from 'react-router-dom';

function greeting(now = new Date()): string {
  const hour = now.getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

export function HomePage() {
  const user = useAuthStore((s) => s.user);
  const conversations = useChatStore((s) => s.conversations);
  const recent = useMemo(
    () => conversationsOf(conversations, user?.id).slice(0, 3),
    [conversations, user?.id]
  );
  const startChat = useStartChat();

  return (
    <div className="mx-auto max-w-5xl px-4 py-10">
      {/* Ask */}
      <section className="rounded-2xl bg-gradient-to-br from-primary-600 to-primary-800 px-6 py-10 text-white shadow-sm sm:px-10">
        <h1 className="text-2xl font-bold sm:text-3xl">
          {greeting()}
          {user?.name ? `, ${user.name}` : ''}!
        </h1>
        <p className="mt-2 text-primary-100">What are you hungry for? Ask about restaurants anywhere.</p>
        <ChatInput
          className="mt-6 [&_input]:border-transparent [&_input]:text-gray-900"
          placeholder="e.g. Ramen near Pike Place Market"
        />
        <div className="mt-4 flex flex-wrap gap-2">
          {CHAT_SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => startChat(s)}
              className="rounded-full bg-white/15 px-3 py-1.5 text-sm text-white hover:bg-white/25"
            >
              {s}
            </button>
          ))}
        </div>
      </section>

      {/* Cuisines */}
      <section className="mt-10">
        <div className="flex items-baseline justify-between">
          <h2 className="text-lg font-semibold text-gray-900">Browse by cuisine</h2>
          <Link to="/explore" className="flex items-center gap-1 text-sm text-primary-700 hover:underline">
            Explore <ArrowRight className="h-4 w-4" aria-hidden />
          </Link>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {CUISINES.map((c) => (
            <Link
              key={c.id}
              to={`/explore?cuisine=${c.id}`}
              className="flex items-center gap-3 rounded-xl border border-gray-200 bg-white px-4 py-3 hover:border-primary-300 hover:shadow-sm"
            >
              <span className="text-2xl" aria-hidden>
                {c.emoji}
              </span>
              <span className="font-medium text-gray-800">{c.label}</span>
            </Link>
          ))}
        </div>
      </section>

      {/* Recent chats */}
      <section className="mt-10">
        <div className="flex items-baseline justify-between">
          <h2 className="text-lg font-semibold text-gray-900">Recent chats</h2>
          {recent.length > 0 && (
            <Link to="/inbox" className="flex items-center gap-1 text-sm text-primary-700 hover:underline">
              Inbox <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
          )}
        </div>
        {recent.length === 0 ? (
          <p className="mt-4 text-sm text-gray-500">Your conversations will appear here.</p>
        ) : (
          <ul className="mt-4 grid gap-3 sm:grid-cols-3">
            {recent.map((c) => {
              const last = [...c.messages].reverse().find((m) => m.role === 'assistant' && m.content);
              return (
                <li key={c.id}>
                  <Link
                    to={`/chat/${c.id}`}
                    className="block h-full rounded-xl border border-gray-200 bg-white p-4 hover:border-primary-300 hover:shadow-sm"
                  >
                    <p className="flex items-center gap-2 font-medium text-gray-900">
                      <MessageCircle className="h-4 w-4 flex-shrink-0 text-primary-600" aria-hidden />
                      <span className="truncate">{c.title}</span>
                    </p>
                    {last && <p className="mt-2 line-clamp-2 text-sm text-gray-600">{plainPreview(last.content)}</p>}
                    <p className="mt-2 text-xs text-gray-400">{relativeTime(c.updatedAt)}</p>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
