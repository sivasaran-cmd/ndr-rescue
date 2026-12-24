// Shared by the console and the customer's chat.
export const $ = id => document.getElementById(id);

export function el(tag, props = {}, ...children) {
  const { data, aria, ...rest } = props;
  const made = Object.assign(document.createElement(tag), rest);
  Object.assign(made.dataset, data);
  for (const [name, value] of Object.entries(aria || {})) made.setAttribute('aria-' + name, value);
  made.append(...children.filter(c => c !== null && c !== undefined && c !== ''));
  return made;
}

export async function api(path, body) {
  const options = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  const answer = await fetch(path, options);
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error(typeof data.detail === 'string' ? data.detail : 'Something went wrong. Please try again.'), { status: answer.status });
  return data;
}

// *Stars* mean bold, as in WhatsApp. Everything is added as text, so a message can never add HTML.
export function message({ sender, text, at }) {
  const tick = text.startsWith('✅ ');  // drawn on its own, because it runs into Tamil and Hindi letters
  const parts = (tick ? text.slice(2) : text).split(/\*([^*\n]+)\*/).map((part, i) => i % 2 ? el('b', {}, part) : part);
  if (tick) parts.unshift(el('span', { className: 'tick' }, '✅'));
  const time = new Date(at).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
  return el('div', { className: 'message ' + sender }, ...parts, el('time', { dateTime: at }, time));
}
