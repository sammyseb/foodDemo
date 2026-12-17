import { beforeEach, describe, expect, it } from 'vitest';
import { conversationsOf, useChatStore } from './chatStore';

const store = () => useChatStore.getState();

describe('chatStore', () => {
  beforeEach(() => useChatStore.setState({ conversations: {}, pendingId: null, error: null }));

  it('starts a conversation titled from the first message', () => {
    const id = store().startConversation('ann', '  Find   Italian food in Seattle  ');
    expect(store().conversations[id]).toMatchObject({ id, ownerId: 'ann', title: 'Find Italian food in Seattle', messages: [] });
    const long = store().startConversation('ann', 'x'.repeat(100));
    expect(store().conversations[long].title).toHaveLength(60);
  });

  it('adds messages and updates the last one', () => {
    const id = store().startConversation('ann', 'hi');
    store().addMessage(id, { role: 'user', content: 'hi' });
    store().addMessage(id, { role: 'assistant', content: '' });
    store().updateLastMessage(id, { content: 'Hello!', restaurants: [{ id: 'r', name: 'R', source: 'google' }] });

    const messages = store().conversations[id].messages;
    expect(messages.map((m) => [m.role, m.content])).toEqual([
      ['user', 'hi'],
      ['assistant', 'Hello!'],
    ]);
    expect(messages[1].restaurants).toHaveLength(1);
  });

  it('ignores updates to unknown conversations', () => {
    store().addMessage('missing', { role: 'user', content: 'x' });
    store().updateLastMessage('missing', { content: 'x' });
    expect(store().conversations).toEqual({});
  });

  it('lists only the owner\'s conversations, newest first, and deletes', async () => {
    const first = store().startConversation('ann', 'first');
    await new Promise((r) => setTimeout(r, 5));
    const second = store().startConversation('ann', 'second');
    store().startConversation('bob', 'not mine');

    expect(conversationsOf(store().conversations, 'ann').map((c) => c.id)).toEqual([second, first]);
    expect(conversationsOf(store().conversations, undefined)).toEqual([]);

    store().deleteConversation(second);
    expect(conversationsOf(store().conversations, 'ann').map((c) => c.id)).toEqual([first]);
  });

  it('keeps at most 50 conversations per user', () => {
    for (let i = 0; i < 55; i++) store().startConversation('ann', `chat ${i}`);
    store().startConversation('bob', 'bob keeps his');
    expect(conversationsOf(store().conversations, 'ann')).toHaveLength(50);
    expect(conversationsOf(store().conversations, 'bob')).toHaveLength(1);
  });

  it('merges server chats, keeping the newer copy and returning local ones to upload', () => {
    const local = store().startConversation('ann', 'local only');
    store().addMessage(local, { role: 'user', content: 'hi' });
    const shared = store().startConversation('ann', 'both');
    store().addMessage(shared, { role: 'user', content: 'newer here' });
    const empty = store().startConversation('ann', 'never used');

    const serverCopy = (id: string, title: string, updatedAt: string) => ({
      id, title, messages: [], createdAt: '2026-01-01T00:00:00Z', updatedAt,
    });
    const toUpload = store().mergeConversations('ann', [
      serverCopy(shared, 'old server copy', '2020-01-01T00:00:00Z'),
      serverCopy('from-server', 'from another browser', '2026-12-01T00:00:00Z'),
    ]);

    expect(toUpload.map((c) => c.id).sort()).toEqual([local, shared].sort());
    expect(toUpload.map((c) => c.id)).not.toContain(empty);
    expect(store().conversations[shared].title).toBe('both');
    expect(store().conversations['from-server']).toMatchObject({ ownerId: 'ann', title: 'from another browser' });
  });

  it('takes the server copy when it is newer', () => {
    const id = store().startConversation('ann', 'mine');
    store().mergeConversations('ann', [
      { id, title: 'edited elsewhere', messages: [], createdAt: '2026-01-01T00:00:00Z', updatedAt: '2999-01-01T00:00:00Z' },
    ]);
    expect(store().conversations[id].title).toBe('edited elsewhere');
  });

  it("clears only one user's chats from the browser", () => {
    store().startConversation('ann', 'a');
    store().startConversation('bob', 'b');
    store().clearConversations('ann');
    expect(Object.values(store().conversations).map((c) => c.ownerId)).toEqual(['bob']);
  });
});
