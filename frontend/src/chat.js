export const ttl = 30 * 60 * 1000;
const key = 'policy-chat-v1';

export function sendOnEnter(event) {
  if (event.key !== 'Enter' || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey ||
      event.nativeEvent.isComposing || event.nativeEvent.keyCode === 229) return;
  event.preventDefault();
  const input = event.currentTarget;
  if (!event.repeat && !input.disabled && input.value.trim()) input.form.requestSubmit();
}

export function readChat(now = Date.now()) {
  try {
    const chat = JSON.parse(sessionStorage.getItem(key));
    if (chat?.expires > now && Array.isArray(chat.turns) &&
        chat.turns.every(t => typeof t?.question === 'string' && typeof t.answer === 'string')) {
      return chat;
    }
    sessionStorage.removeItem(key);
  } catch { /* Storage may be disabled. */ }
  return {turns: [], expires: 0};
}

export function saveChat(chat) {
  try {
    if (chat.turns.length) sessionStorage.setItem(key, JSON.stringify(chat));
    else sessionStorage.removeItem(key);
  } catch { /* Keep the current transcript in React when storage is unavailable. */ }
}

export function appendTurn(turns, question, answer, now = Date.now()) {
  return {turns: [...turns, {question, answer}].slice(-10), expires: now + ttl};
}

export function recentContext(turns) {
  return turns.slice(-5).map(({question, answer}) => ({
    question: question.slice(0, 1000), answer: answer.slice(0, 1200)
  }));
}

// Only standalone user commands may reset a chat. Never inspect model output.
export function chatCommand(text) {
  const command = text.trim().toLowerCase().replace(/\s+/g, ' ')
    .replace(/[.!?]+$/, '').replace(/^(?:(?:can|could|would) you )?(?:please )?/, '')
    .replace(/,? please$/, '');
  if (command === '/clear' ||
      /^(clear|delete|erase|reset) (?:(?:my|this|the|our|current|all) )*(?:(?:chat|conversation) )?(?:history|messages|chat|conversation)$/.test(command)) return 'clear';
  if (command === '/new' || /^(?:start (?:a )?)?new (?:chat|conversation)$/.test(command)) return 'new';
  return null;
}
