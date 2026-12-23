import test from 'node:test';
import assert from 'node:assert/strict';
import {appendTurn, chatCommand, readChat, recentContext, saveChat, sendOnEnter, ttl} from './chat.js';

test('plain Enter sends once while editing and IME keys keep their native behaviour', () => {
  let sent = 0, prevented = 0;
  const input = { value: 'Question', form: { requestSubmit() { sent++; } } };
  const press = options => sendOnEnter({key: 'Enter', nativeEvent: {}, currentTarget: input,
    preventDefault() { prevented++; }, ...options});
  press({shiftKey: true});
  press({nativeEvent: {isComposing: true}});
  press({nativeEvent: {keyCode: 229}});
  press({key: 'a'});
  assert.equal(prevented, 0);
  press();
  assert.equal(prevented, 1);
  assert.equal(sent, 1);
  press({repeat: true});
  press({currentTarget: {...input, disabled: true}});
  press({currentTarget: {...input, value: '   '}});
  assert.equal(sent, 1);
});

test('reload, new chat and inactivity expiry', () => {
  const store = new Map();
  globalThis.sessionStorage = {
    setItem: (k,v) => store.set(k,v), getItem: k => store.get(k), removeItem: k => store.delete(k)
  };
  try {
    const first = appendTurn([], 'Explain PMEGP', 'Overview', 100);
    const chat = appendTurn(first.turns, 'Who can apply?', 'Eligibility', 200);
    saveChat(chat);
    assert.deepEqual(readChat(300).turns, chat.turns);
    saveChat({turns: []});
    assert.deepEqual(readChat(300).turns, []);
    saveChat(chat);
    assert.deepEqual(readChat(200 + ttl).turns, []);
    assert.equal(store.size, 0);
  } finally { delete globalThis.sessionStorage; }
});

test('history and follow-up context have independent bounds', () => {
  let turns = [];
  for (let i=0; i<12; i++) turns = appendTurn(turns, String(i), 'a'.repeat(2000)).turns;
  assert.equal(turns.length, 10);
  assert.equal(turns[0].question, '2');
  assert.equal(turns[0].answer.length, 2000);
  assert.deepEqual(recentContext(turns).map(t => t.question), ['7','8','9','10','11']);
  assert.equal(recentContext(turns)[0].answer.length, 1200);
});

test('only explicit standalone chat commands can clear or switch history', () => {
  for (const text of ['clear history', 'Please clear my chat history.', '/clear',
                      'Can you delete this conversation?', 'CLEAR  THE HISTORY']) {
    assert.equal(chatCommand(text), 'clear');
  }
  for (const text of ['new chat', '/new', 'Start a new conversation']) {
    assert.equal(chatCommand(text), 'new');
  }
  for (const text of ['How do I clear history?', 'Do not delete chat', 'Explain new chat',
                      'clear history and find schemes', 'What is the history of PMEGP?']) {
    assert.equal(chatCommand(text), null);
  }
});
