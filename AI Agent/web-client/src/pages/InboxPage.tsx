import { useAuthStore } from '@/features/auth/stores/authStore';
import { conversationsOf, useChatStore } from '@/features/chat/stores/chatStore';
import { plainPreview, relativeTime } from '@/shared/utils/text';
import { MessageCircle, SquarePen, Trash2, UtensilsCrossed } from 'lucide-react';
import { useMemo } from 'react';
import { Link } from 'react-router-dom';

export function InboxPage() {
  const userId = useAuthStore((s) => s.user?.id);
  const all = useChatStore((s) => s.conversations);
  const deleteConversation = useChatStore((s) => s.deleteConversation);
  const conversations = useMemo(() => conversationsOf(all, userId), [all, userId]);

  return (
    <div className="mx-auto max-w-3xl px-4 py-8">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Inbox</h1>
          <p className="mt-1 text-gray-600">Your saved conversations. Open one to pick up where you left off.</p>
        </div>
        <Link
          to="/chat"
          className="flex items-center gap-1.5 rounded-lg bg-primary-600 px-3 py-2 text-sm font-medium text-white hover:bg-primary-700"
        >
          <SquarePen className="h-4 w-4" aria-hidden />
          New chat
        </Link>
      </div>

      {conversations.length === 0 ? (
        <div className="mt-12 text-center text-gray-500">
          <MessageCircle className="mx-auto h-10 w-10 text-gray-300" aria-hidden />
          <p className="mt-3">No conversations yet.</p>
          <Link to="/chat" className="mt-2 inline-block text-primary-700 hover:underline">
            Start one
          </Link>
        </div>
      ) : (
        <ul className="mt-6 divide-y divide-gray-200 overflow-hidden rounded-xl border border-gray-200 bg-white">
          {conversations.map((c) => {
            const last = [...c.messages].reverse().find((m) => m.role === 'assistant' && m.content);
            const places = c.messages.reduce((n, m) => n + (m.restaurants?.length ?? 0), 0);
            return (
              <li key={c.id} className="group flex items-start gap-3 px-4 py-4 hover:bg-gray-50">
                <Link to={`/chat/${c.id}`} className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-3">
                    <p className="truncate font-medium text-gray-900">{c.title}</p>
                    <span className="flex-shrink-0 text-xs text-gray-400">{relativeTime(c.updatedAt)}</span>
                  </div>
                  {last && <p className="mt-1 line-clamp-2 text-sm text-gray-600">{plainPreview(last.content, 160)}</p>}
                  <p className="mt-1 flex items-center gap-3 text-xs text-gray-400">
                    <span>{c.messages.filter((m) => m.role === 'user').length} messages</span>
                    {places > 0 && (
                      <span className="flex items-center gap-1">
                        <UtensilsCrossed className="h-3 w-3" aria-hidden />
                        {places} places
                      </span>
                    )}
                  </p>
                </Link>
                <button
                  type="button"
                  onClick={() => {
                    if (window.confirm(`Delete "${c.title}"?`)) deleteConversation(c.id);
                  }}
                  aria-label={`Delete conversation ${c.title}`}
                  className="rounded p-1.5 text-gray-400 opacity-60 hover:bg-red-50 hover:text-red-600 group-hover:opacity-100"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
