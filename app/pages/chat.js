import { $, api, el, message } from './common.js';

const LABELS = {
  en: { about: 'Delivery assistant', type: 'Type a message', send: 'Send', typing: 'Typing…', ring: 'Incoming call', call: 'On a call', over: 'Call ended', answer: 'Answer', decline: 'Decline', hangup: 'Hang up', close: 'Close', novoice: 'This phone has no voice for this language. Please read the text.', failed: 'Not sent. Please try again.', ended: 'The call has ended. You can reply here instead.', gone: 'This chat could not be loaded.' },
  hinglish: { about: 'Delivery assistant', type: 'Message likhein', send: 'Bhejein', typing: 'Likh rahe hain…', ring: 'Call aa rahi hai', call: 'Call chal rahi hai', over: 'Call khatam', answer: 'Uthayein', decline: 'Kaatein', hangup: 'Call kaatein', close: 'Band karein', novoice: 'Is phone mein is bhasha ki awaaz nahi hai. Please text padhein.', failed: 'Message nahi gaya. Please dobara bhejein.', ended: 'Call khatam ho gayi. Aap yahan reply kar sakte hain.', gone: 'Yeh chat nahi khul payi.' },
  hi: { about: 'डिलीवरी असिस्टेंट', type: 'मैसेज लिखें', send: 'भेजें', typing: 'लिख रहे हैं…', ring: 'कॉल आ रही है', call: 'कॉल चल रही है', over: 'कॉल समाप्त', answer: 'उठाएँ', decline: 'काटें', hangup: 'कॉल काटें', close: 'बंद करें', novoice: 'इस फ़ोन में इस भाषा की आवाज़ नहीं है। कृपया टेक्स्ट पढ़ें।', failed: 'मैसेज नहीं गया। कृपया दोबारा भेजें।', ended: 'कॉल समाप्त हो गई। आप यहाँ जवाब दे सकते हैं।', gone: 'यह चैट नहीं खुल पाई।' },
  ta: { about: 'டெலிவரி உதவியாளர்', type: 'மெசேஜ் எழுதவும்', send: 'அனுப்பு', typing: 'எழுதுகிறோம்…', ring: 'அழைப்பு வருகிறது', call: 'அழைப்பில் உள்ளீர்கள்', over: 'அழைப்பு முடிந்தது', answer: 'எடுக்கவும்', decline: 'நிராகரி', hangup: 'அழைப்பை முடி', close: 'மூடு', novoice: 'இந்த போனில் இந்த மொழிக்கான குரல் இல்லை. எழுத்தைப் படிக்கவும்.', failed: 'அனுப்ப முடியவில்லை. மீண்டும் முயற்சிக்கவும்.', ended: 'அழைப்பு முடிந்தது. இங்கேயே பதில் அனுப்பலாம்.', gone: 'இந்த சாட்டை திறக்க முடியவில்லை.' },
};

const id = location.pathname.split('/').pop();
let shown = 0, labels = LABELS.en, language = '', sending = false;

function speak(words) {
  if (words === language) return;
  language = words;
  labels = LABELS[language] || LABELS.en;
  document.documentElement.lang = language === 'hinglish' ? 'hi-Latn' : language;
  for (const [place, label] of [['about', 'about'], ['send', 'send'], ['typing', 'typing'], ['answer', 'answer'], ['decline', 'decline'], ['novoice', 'novoice']]) $(place).textContent = labels[label];
  $('text').placeholder = labels.type;
  $('text').setAttribute('aria-label', labels.type);
}

function complain(text) { $('problem').textContent = text; $('problem').hidden = !text; }

async function load() {
  try {
    const state = await api('/api/chat/' + id);
    speak(state.language);
    $('brand').textContent = state.brand;
    $('initial').textContent = state.brand[0];
    document.title = state.brand + ' delivery chat';
    if (state.messages.length > shown) {
      $('log').append(...state.messages.slice(shown).map(message));
      $('log').scrollTop = $('log').scrollHeight;
      shown = state.messages.length;
    }
    if ($('taps').dataset.shown !== state.suggestions.join('|')) {
      $('taps').dataset.shown = state.suggestions.join('|');
      $('taps').replaceChildren(...state.suggestions.map(text => el('button', { onclick: () => send(text) }, text)));
    }
    ring(state.ringing);
  } catch (problem) { complain(problem.status === 404 ? labels.gone : labels.gone); }
}

async function send(text) {
  if (sending || !text.trim()) return;
  sending = true; complain('');
  $('send').disabled = true; $('taps').hidden = true; $('typing').hidden = false;
  try {
    await api('/api/chat/' + id, { text });
    if ($('text').value === text) $('text').value = '';
  } catch { complain(labels.failed); }
  $('typing').hidden = true; $('taps').hidden = false; $('send').disabled = false;
  sending = false;
  await load();
}

$('form').onsubmit = async event => { event.preventDefault(); await send($('text').value); $('text').focus(); };

// The call. The browser's own voice reads the words, and the keypad is the only way to answer, so nothing is recorded.

const voices = () => window.speechSynthesis?.getVoices() || [];
voices();  // some browsers load their voices only after the first question

function say(text, spoken) {
  const mine = voices().filter(v => v.lang.toLowerCase().startsWith(spoken));
  const voice = mine.find(v => v.localService && v.lang.replace('_', '-').endsWith('-IN')) || mine.find(v => v.localService) || mine[0];
  $('novoice').hidden = !!voice || !text;
  window.speechSynthesis?.cancel();
  if (!voice || !text) return;
  speechSynthesis.speak(Object.assign(new SpeechSynthesisUtterance(text), { voice, lang: voice.lang }));
}

function ring(ringing) {
  if (ringing && !$('call').open) {
    $('who').textContent = labels.ring; $('ringing').hidden = false; $('live').hidden = true;
    $('call').showModal();
  } else if (!ringing && $('call').open && !$('ringing').hidden) $('call').close();
}

let pressing = false;
async function press(key) {
  if (pressing) return;
  pressing = true;
  try {
    const next = await api('/api/call/' + id, { key });
    $('words').textContent = next.say;
    say(next.say, next.language);
    if (!next.say) $('call').close();
    else {
      $('ringing').hidden = true; $('live').hidden = false;
      $('who').textContent = next.over ? labels.over : labels.call;
      for (const button of $('pad').children) button.disabled = !next.keys.includes(button.textContent);
      $('hangup').textContent = next.over ? labels.close : labels.hangup;
      $('hangup').onclick = next.over ? () => { window.speechSynthesis?.cancel(); $('call').close(); } : () => press('hangup');
    }
    pressing = false;
    await load();
  } catch {
    window.speechSynthesis?.cancel();
    $('call').close();
    pressing = false;
    await load();
    complain(labels.ended);
  }
}

for (const key of '1234567890') $('pad').append(el('button', { onclick: () => press(key) }, key));
$('answer').onclick = () => press('answer');
$('decline').onclick = () => press('decline');
$('call').oncancel = event => event.preventDefault();
$('call').onkeydown = event => { const button = [...$('pad').children].find(b => b.textContent === event.key); if (button && !button.disabled && !$('live').hidden) press(event.key); };

speak('en');
load();
setInterval(() => document.hidden || sending || load(), 3000);
