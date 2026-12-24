import { $, api, el, message } from './common.js';

const VIEWS = [['', 'All'], ['ops', 'Needs the team'], ['open', 'Agent talking'], ['rescued', 'Rescued'], ['returned', 'Returned'], ['ended', 'Ended']];
const REASONS = { unreachable: 'Unreachable', address: 'Address issue', refused: 'Refused', later: 'Asked for later', cash: 'Cash not ready' };
const LANGUAGES = { en: 'English', hinglish: 'Hinglish', hi: 'Hindi', ta: 'Tamil' };
const NEXT = { remind: 'Reminder', call: 'Voice call', hand_over: 'Pass to the team', resend: 'Try the TMS again', hang_up: 'End the call' };
const EVENTS = {
  ndr_received: 'Delivery failed', message_out: 'Message sent', message_in: 'Customer replied', agent: 'Agent', tms_saved: 'Saved in the TMS',
  tms_waiting: 'TMS did not answer', tms_refused: 'TMS said no', reminder: 'Reminder sent', handed_over: 'Passed to the team',
  taken_over: 'Team took over', given_back: 'Given back', closed: 'Closed', not_contacted: 'Not contacted', call_started: 'Call started',
  call_answered: 'Call answered', call_key: 'Pressed key', call_missed: 'Call missed', call_declined: 'Call declined', call_ended: 'Call ended',
  call_dropped: 'Call dropped',
};
const TMS_WORDS = {
  NDR: 'Failed, waiting for action', REATTEMPT_SCHEDULED: 'Re-attempt scheduled', RTO_CONFIRMED: 'Return confirmed', COD: 'Cash on delivery',
  PREPAID_PENDING: 'Prepaid, payment link sent',
};
const FILTERS = ['source', 'reason', 'language', 'brand', 'search'];

let view = '', current = location.hash.slice(1), seen = {}, inTms = null;

// Small helpers

const capital = text => text && text[0].toUpperCase() + text.slice(1);
const words = code => TMS_WORDS[code] || capital(code.replaceAll('_', ' ').toLowerCase());

const when = at => new Date(at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });

function ago(at) {
  const minutes = Math.round((Date.now() - new Date(at)) / 60000);
  return minutes < 1 ? 'now' : minutes < 60 ? `${minutes} min` : minutes < 1440 ? `${Math.round(minutes / 60)} h` : `${Math.round(minutes / 1440)} d`;
}

function duration(minutes) {
  if (minutes === null) return ['–', ''];
  return minutes < 1 ? ['<1', ' min'] : minutes < 90 ? [Math.round(minutes), ' min'] : [(minutes / 60).toFixed(1), ' h'];
}

function chip(c) {
  const kind = c.status === 'ops' ? 'ops' : c.outcome || c.status;
  const text = { ops: c.held ? 'With the team' : 'Needs the team', open: 'Agent talking', rescued: 'Rescued', returned: 'Returned', opted_out: 'Opted out' }[kind] || 'Ended';
  return el('span', { className: 'chip ' + kind }, text);
}

function facts(rows) {
  return el('dl', {}, ...rows.filter(([, value]) => value).flatMap(([name, value]) => [el('dt', {}, name), el('dd', {}, value)]));
}

// Redraw a part only when its data changed. Otherwise a click or a half-typed reply would be lost every few seconds.
function draw(id, data, ...parts) {
  const now = JSON.stringify(data);
  if (seen[id] === now) return;
  seen[id] = now;
  $(id).replaceChildren(...parts.flatMap(part => part()));
}

let timer;
function complain(text) {
  $('problem').textContent = text;
  $('problem').hidden = !text;
  clearTimeout(timer);
  if (text) timer = setTimeout(() => complain(''), 7000);
}

const attempt = work => async event => {
  event?.preventDefault?.();
  const button = event?.submitter || (event?.currentTarget?.tagName === 'BUTTON' ? event.currentTarget : null);
  if (button) button.disabled = true;
  try { await work(event); complain(''); } catch (problem) {
    if (problem.status === 401) location.href = '/login' + location.hash;
    complain(problem.message === 'Failed to fetch' ? 'No connection to the server.' : problem.message);
  }
  if (button) button.disabled = false;
};

// The list and the numbers

async function refresh() {
  const query = new URLSearchParams({ view, ...Object.fromEntries(FILTERS.map(f => [f, $(f).value])) });
  const { metrics: m, chats, brands } = await api('/api/ops/overview?' + query);
  const none = '–';
  draw('numbers', m, () => [
    ['Contacted', m.contacted], ['Resolved', m.resolved], ['Rescued', m.rescued, m.rescued_pct === null ? '' : ` ${m.rescued_pct}%`],
    ['Median time to resolve', ...duration(m.median_minutes)],
    ['Est. cost per rescue', m.cost_per_rescue === null ? none : '₹' + m.cost_per_rescue], ['Waiting for the team', m.views.ops],
  ].map(([name, value, extra]) => el('div', { className: name.startsWith('Waiting') && value ? 'waiting' : '' }, el('dt', {}, name), el('dd', {}, String(value), extra ? el('small', {}, extra) : ''))));
  draw('views', [m.views, view], () => VIEWS.map(([key, name]) =>
    el('button', { aria: { pressed: key === view }, onclick: attempt(() => { view = key; return refresh(); }) }, `${name} ${m.views[key]}`)));
  if (seen.brands !== String(brands)) {
    const chosen = $('brand').value;
    $('brand').replaceChildren(el('option', { value: '' }, 'Any brand'), ...brands.map(b => el('option', { value: b }, b)));
    $('brand').value = chosen;
    seen.brands = String(brands);
  }
  draw('rows', [chats, current, Math.floor(Date.now() / 60000)], () => chats.length ? chats.map(c =>
    el('button', { className: 'row', aria: { current: c.id === current }, onclick: attempt(() => open(c.id)) },
      el('b', {}, c.name || c.awb), chip(c),
      el('small', {}, `${REASONS[c.reason]} · ${c.brand} · ${LANGUAGES[c.language]}`), el('small', { title: when(c.updated_at) }, ago(c.updated_at)),
      c.status === 'ops' && c.note ? el('small', { className: 'why' }, capital(c.note)) : ''))
    : [el('p', { className: 'empty' }, m.views[''] ? 'No chats match.' : 'No chats yet. Create a test parcel to try the agent.')]);
  if (current) await showChat();
}

async function open(id) {
  current = id; inTms = null; seen.talk = seen.facts = '';
  history.replaceState(null, '', '#' + id);
  $('page').classList.add('chosen');
  $('page').classList.remove('show-facts');
  await refresh();
}

function closeChat() {
  current = '';
  history.replaceState(null, '', location.pathname);
  $('page').classList.remove('chosen', 'show-facts');
  $('talk').replaceChildren(el('p', { className: 'empty' }, 'Choose a chat on the left.'));
  $('facts').replaceChildren();
}

// One chat

async function showChat() {
  const id = current;
  let c;
  try { c = await api('/api/ops/chats/' + id); } catch (problem) { if (problem.status === 404) return closeChat(); throw problem; }
  if (id !== current) return;  // another chat was opened while this one was loading
  const act = (action, body = {}) => attempt(async () => { await api(`/api/ops/chats/${id}/${action}`, body); seen.talk = seen.facts = ''; await refresh(); });
  const typed = $('say')?.value || '', focused = document.activeElement?.id === 'say';
  const old = $('log'), place = old && old.scrollTop, atEnd = !old || old.scrollTop + old.clientHeight > old.scrollHeight - 40;
  const { timeline, ...rest } = c;

  draw('talk', rest, () => {
    const waiting = c.status === 'ops', silent = c.status === 'opted_out';
    const log = el('div', { className: 'messages', id: 'log', aria: { live: 'polite' } }, ...c.messages.map(message));
    return [
      el('header', {},
        el('button', { className: 'back', onclick: closeChat }, 'Back'),
        el('h2', {}, c.parcel.name || c.parcel.awb), chip(c),
        el('div', { className: 'actions' },
          el('button', { className: 'facts-button', onclick: () => $('page').classList.add('show-facts') }, 'Parcel'),
          !c.held && !silent ? el('button', { className: 'main', onclick: act('takeover') }, 'Take over') : '',
          c.held ? el('button', { onclick: act('release') }, 'Give back to agent') : '',
          !c.held && ['open', 'ops'].includes(c.status) ? el('button', { onclick: act('call'), disabled: ['ringing', 'live'].includes(c.call) }, { ringing: 'Ringing…', live: 'On a call' }[c.call] || 'Call customer') : '',
          waiting ? el('button', { onclick: act('finish') }, 'Close') : '')),
      c.note ? el('p', { className: 'note' }, waiting && !c.held ? 'Waiting for the team: ' + c.note : capital(c.note)) : '',
      log,
      c.held ? el('form', { className: 'reply', onsubmit: attempt(async () => { const text = $('say').value; await api(`/api/ops/chats/${id}/reply`, { text }); $('say').value = ''; await refresh(); }) },
        el('input', { id: 'say', placeholder: 'Reply as the team', aria: { label: 'Reply as the team' }, maxLength: 2000, required: true, autocomplete: 'off' }), el('button', { className: 'main' }, 'Send')) : '',
    ].filter(Boolean);
  });
  if ($('say') && !$('say').value && typed) $('say').value = typed;
  if (focused) $('say')?.focus();
  // Stay at the newest message, unless the reader has scrolled up in this same chat.
  if ($('log') !== old) $('log').scrollTop = atEnd || seen.chat !== id ? $('log').scrollHeight : place;
  seen.chat = id;

  const p = c.parcel, money = p.cash && p.amount ? `₹${p.amount}, cash on delivery` : 'Prepaid';
  draw('facts', [c.held, c.plan, c.saved, timeline, c.next_step, c.due_at, inTms, c.days], () => [
    el('section', {}, el('button', { className: 'back', onclick: () => $('page').classList.remove('show-facts') }, 'Back to the chat'), el('h3', {}, 'Parcel'), facts([
      ['AWB', p.awb], ['Item', p.item], ['To pay', money], ['Brand', p.brand], ['Failed because', `${REASONS[p.reason]}: ${p.remark}`],
      ['Attempts', String(p.attempt || '')], ['Phone', c.phone], ['Address', [p.address, p.landmark, p.city, p.pincode].filter(Boolean).join(', ')],
      ['Next step', c.next_step ? `${NEXT[c.next_step]}, ${when(c.due_at)}` : ''],
      ['Chat link', el('a', { href: '/chat/' + c.id, target: '_blank', rel: 'noopener' }, 'Open as the customer')]])),
    c.held && c.source !== 'hook' ? el('section', {}, el('h3', {}, 'Agreed something by phone? Save it here'),
      el('form', { onsubmit: attempt(async () => { await api(`/api/ops/chats/${id}/book`, { date: $('day').value, slot: $('slot').value }); seen.talk = ''; await refresh(); }) },
        el('select', { id: 'day', aria: { label: 'Day' } }, ...c.days.map(d => el('option', { value: d.date }, d.label))),
        el('select', { id: 'slot', aria: { label: 'Time' } }, ...['morning', 'afternoon', 'evening'].map(s => el('option', { value: s }, s[0].toUpperCase() + s.slice(1)))),
        el('button', { className: 'main' }, 'Book this slot'),
        el('button', { type: 'button', className: 'danger', onclick: sure(act('return'), 'Really return it?') }, 'Return to the brand'))) : null,
    c.source === 'hook' ? el('section', {}, el('p', { className: 'muted' }, 'Started by an automated test, with its own TMS key.')) : el('section', {}, el('h3', {}, 'What the TMS shows now'),
      inTms ? facts([['Status', words(inTms.status)], ['Next attempt', inTms.next_attempt ? `${inTms.next_attempt.date}, ${inTms.next_attempt.slot}` : 'None'],
        ['Payment', words(inTms.payment_mode)], ['Address', [inTms.address.line1, inTms.address.landmark, inTms.address.city, inTms.address.pincode].filter(Boolean).join(', ')],
        ['Opted out', inTms.opted_out ? 'Yes' : 'No'], ['Its log', el('span', {}, inTms.timeline.map(t => words(t.event)).join(' → '))]]) : '',
      el('button', { onclick: attempt(async () => { inTms = await api(`/api/ops/chats/${id}/tms`); await showChat(); }) }, inTms ? 'Check again' : 'Check the TMS')),
    el('section', {}, el('h3', {}, 'Timeline'), el('ol', { className: 'timeline' }, ...timeline.map(e =>
      el('li', { className: e.kind }, el('b', {}, EVENTS[e.kind] || e.kind), e.detail ? ': ' + e.detail : '', el('br'), el('time', { dateTime: e.at }, when(e.at)))))),
  ].filter(Boolean));
}


// A second click confirms, instead of a pop-up.
function sure(work, question) {
  return event => {
    const button = event.currentTarget;
    if (button.dataset.sure) return work(event);
    const before = button.textContent;
    button.dataset.sure = 'yes'; button.textContent = question;
    setTimeout(() => { delete button.dataset.sure; button.textContent = before; }, 4000);
  };
}

// Buttons at the top

$('new').onclick = () => $('dialog').showModal();
$('cancel').onclick = () => $('dialog').close();
$('test').onsubmit = attempt(async () => {
  const { id } = await api('/api/ops/test-parcel', { reason: $('test-reason').value, language: $('test-language').value, name: $('test-name').value });
  $('dialog').close();
  view = '';
  await open(id);
});
$('logout').onclick = attempt(async () => { await api('/api/logout', {}); location.href = '/login'; });
for (const filter of FILTERS) $(filter).oninput = attempt(refresh);

if (current) $('page').classList.add('chosen');
attempt(refresh)();
setInterval(() => document.hidden || attempt(refresh)(), 4000);
