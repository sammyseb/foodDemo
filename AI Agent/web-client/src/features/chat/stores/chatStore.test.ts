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
});
