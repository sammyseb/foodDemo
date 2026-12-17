import { ChatContainer } from '@/features/chat/components';
import { useChatStore } from '@/features/chat/stores/chatStore';
import { Navigate, useParams } from 'react-router-dom';

export function ChatPage() {
  const { conversationId } = useParams();
  const exists = useChatStore((s) => (conversationId ? conversationId in s.conversations : true));

  // A link to a deleted (or another browser's) conversation starts a new chat.
  if (!exists) return <Navigate to="/chat" replace />;

  return (
    <div className="h-[calc(100vh-3.5rem)]">
      <ChatContainer key={conversationId ?? 'new'} conversationId={conversationId} className="h-full" />
    </div>
  );
}
