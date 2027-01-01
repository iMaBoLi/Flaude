const $ = id => document.getElementById(id);
let chat = Number(localStorage.chat) || null;
let quote = '', drawn = '', timer, state = null, wasBusy = new Set();
let accountKey = '';
let me = null; // the signed-in user
let shown = {chat: null, count: 0}, launched = false; // for the message animations

/* Notifications stack in a corner, newest last; problems stay longer. */
function note(text, tone = 'info') {
  const toast = el('div', 'toast ' + tone, el('span', 'grow', text));
  toast.setAttribute('role', tone === 'error' ? 'alert' : 'status');
  toast.dir = 'auto';
  const gone = () => {
    if (toast.classList.contains('leaving')) return;
    toast.classList.add('leaving');
    setTimeout(() => toast.remove(), 200);
  };
  const close = btn('✕', gone, 'ghost');
  close.setAttribute('aria-label', 'Dismiss');
  toast.append(close);
  [...$('toasts').children].filter(t => t.firstChild.textContent === text).forEach(t => t.remove());
  $('toasts').append(toast);
  while ($('toasts').children.length > 3) $('toasts').firstChild.remove();
  setTimeout(gone, tone === 'error' ? 10000 : 5000);
}
/* A button that is working: it cannot be pressed twice and shows a spinner. */
function busy(button, on) {
  button.disabled = on;
  if (on) button.setAttribute('aria-busy', 'true');
  else button.removeAttribute('aria-busy');
}
function show(signedIn) { $('app').hidden = !signedIn; $('signin').hidden = signedIn; }

async function api(path, body) {
  const response = await fetch('/api/' + path, body === undefined ? {} : {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Requested-With': 'railway-web'},
    body: JSON.stringify(body)
  });
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && path !== 'signin') showSignIn();
  if (!response.ok) throw new Error(data.error || 'HTTP ' + response.status);
  return data;
}
async function call(path, body) {
  try {
    const data = await api(path, body);
    if (data.note) note(data.note);
    return data;
  } catch (error) { note(error.message, 'error'); }
}

function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...children.filter(c => c !== null && c !== undefined && c !== ''));
  return node;
}
function auto(tag, cls, ...children) { const node = el(tag, cls, ...children); node.dir = 'auto'; return node; }
function btn(text, click, cls) {
  const node = el('button', cls, text);
  node.type = 'button';
  node.onclick = click;
  return node;
}
const sure = text => dialog(text || 'Are you sure?');
const query = params => new URLSearchParams(params).toString();

/* ---------------- chat ---------------- */

function setQuote(text) {
  quote = text;
  $('quote').textContent = text.slice(0, 140);
  $('quotebar').hidden = !text;
}
/* Every chat has its own box. Its text stays saved until it is sent or erased; attached files and
   the quoted message stay with the chat while the page is open. */
let boxChat; // the chat whose unsent message is in the box
const kept = new Map(); // chat -> files and quote
const draftKey = id => 'draft:' + (localStorage.owner || '') + ':' + (id || 'new');
function setDraft(id, text) {
  if (text) localStorage[draftKey(id)] = text;
  else localStorage.removeItem(draftKey(id));
}
function showDraft() {
  if (boxChat === chat) return;
  if (boxChat !== undefined) kept.set(boxChat, {files, quote});
  boxChat = chat;
  const other = kept.get(chat) || {files: [], quote: ''};
  files = other.files;
  setQuote(other.quote);
  drawFiles();
  $('text').value = localStorage[draftKey(chat)] || '';
  grow();
}
function openChat(id) {
  chat = id;
  localStorage.chat = id || '';
  showDraft();
  $('side').classList.remove('open');
  if (id) { drawn = ''; $('log').replaceChildren(...skeletons(3)); }
  refresh();
}
/* A chat in a list: its name cut to the box, and a three-dot button for its actions. */
function chatRow(title, detail, on, open, items) {
  const node = btn('', open, 'chatname');
  node.append(auto('span', '', title), detail ? auto('small', '', detail) : '');
  node.title = title;
  const dots = btn('⋮', () => openMenu(dots, title, items()), 'dots');
  dots.setAttribute('aria-label', 'Chat options');
  const row = el('div', 'chatrow' + (on ? ' on' : ''), node, dots);
  row.oncontextmenu = e => { e.preventDefault(); openMenu(dots, title, items()); };
  return row;
}
/* The actions of a chat: a card beside its button, or a sheet from the bottom on phones.
   A row is [icon, label, hint, run, class]; null draws a divider. */
let menuAnchor;
function menuRow([name, label, hint, run, cls]) {
  const node = btn('', () => { closeMenu(); run(); }, 'menuitem ' + (cls || ''));
  node.setAttribute('role', 'menuitem');
  node.append(el('span', 'mi', icon(name)), el('span', 'mt', el('b', '', label), el('small', '', hint)));
  return node;
}
function openMenu(anchor, title, items) {
  const menu = $('chatmenu');
  menuAnchor = anchor;
  menu.replaceChildren(el('div', 'menuhead', el('small', '', 'Chat'), auto('b', '', title)),
    ...items.map(item => item ? menuRow(item) : el('hr')));
  menu.hidden = false;
  const at = anchor.getBoundingClientRect();
  menu.style.top = Math.max(8, Math.min(at.bottom + 4, innerHeight - menu.offsetHeight - 8)) + 'px';
  menu.style.left = Math.max(8, at.right - menu.offsetWidth) + 'px';
  menu.querySelector('.menuitem').focus({preventScroll: true});
}
function closeMenu() { $('chatmenu').hidden = true; }
$('chatmenu').onkeydown = e => {
  const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
  if (!step) return;
  e.preventDefault();
  const items = [...$('chatmenu').querySelectorAll('.menuitem')];
  items[(items.indexOf(document.activeElement) + step + items.length) % items.length].focus();
};
// On phones a menu is a sheet over a dimmed page: a tap outside only closes it.
document.addEventListener('click', e => {
  if (!phone.matches || ($('chatmenu').hidden && $('usermenu').hidden) || e.target.closest('#chatmenu, #usermenu')) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  closeMenu();
  closeUserMenu();
}, true);
document.addEventListener('click', e => { if (!e.target.closest('#chatmenu, .dots')) closeMenu(); }, true);
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !$('chatmenu').hidden) { closeMenu(); menuAnchor?.focus(); }
});
// Only a change of width moves the button: a phone keyboard or address bar changes the height.
let menuWidth = innerWidth;
window.addEventListener('resize', () => { if (innerWidth !== menuWidth) closeMenu(); menuWidth = innerWidth; });

const pins = () => JSON.parse(localStorage.pins || '[]');
function togglePin(id) {
  const ids = pins();
  localStorage.pins = JSON.stringify(ids.includes(id) ? ids.filter(i => i !== id) : [...ids, id].slice(-50));
  savePrefs();
  drawFind();
}

function chatItems(id) {
  const info = () => state.chats.find(c => c.id === id) || {};
  const pinned = pins().includes(id);
  return [
    ['pin', pinned ? 'Unpin' : 'Pin to top', pinned ? 'Back to its date' : 'Keep it first in the list', () => togglePin(id)],
    ['box', info().archived ? 'Unarchive' : 'Archive', info().archived ? 'Back into the list' : 'Hide it from the list, keep it',
      async () => { if (await call('archive', {chat: id, archived: !info().archived})) { await refresh(); drawFind(); } }],
    ['rename', 'Rename', 'Give it a new title', async () => {
      const title = await dialog('New title', info().title);
      if (title && await call('rename', {chat: id, title})) { drawFind(); refresh(); }
    }],
    info().has_task && !info().busy ? ['retry', 'Check result', 'Read the last answer again',
      async () => { if (await call('last', {chat: id})) openChat(id); }] : false,
    ['next', 'Continue in a new chat', 'A fresh chat that remembers this one',
      async () => { const data = await call('continue', {chat: id}); if (data) openChat(data.chat); }],
    null,
    ['page', 'Export as HTML', 'A page to read or share', () => location.href = '/api/export?chat=' + id],
    ['note', 'Export as Markdown', 'Plain text with formatting', () => location.href = '/api/export?format=md&chat=' + id],
    null,
    ['remove', 'Delete chat', 'This cannot be undone', async () => {
      if (!await sure('Delete this chat?') || !await call('delete-chat', {chat: id})) return;
      setDraft(id, '');
      kept.delete(id);
      if (id === chat) openChat(null); else await refresh();
      drawFind();
    }, 'danger']].filter(item => item !== false);
}
const chatButton = (c, detail) => chatRow(c.title || 'New chat', detail, c.id === chat, () => openChat(c.id), () => chatItems(c.id));

/* A sent message without the lines that only name its files. */
const plainRequest = text => text.split('\n').filter(line => !line.startsWith('📎 ')).join('\n').trim();
/* Put an earlier message back in the box, and send it at once when asked. History stays as it was. */
function reuse(text, now) {
  if ($('text').value.trim() || files.length || quote) return note('Send or clear what is in the box first.');
  const plain = plainRequest(text), lost = plain !== text.trim();
  $('text').value = plain;
  grow();
  $('text').focus();
  if (lost) note('Attach the files again before sending.');
  else if (now) send();
}

function message(m) {
  const role = ['user', 'agent'].includes(m.role) ? m.role : 'system';
  const name = {user: 'You', agent: 'Flaude', system: 'System'}[role];
  const head = el('div', 'who', role === 'agent' ? Object.assign(el('img', 'botlogo'), {src: '/static/logo.svg', alt: ''}) : null,
    role === 'agent' ? el('b', '', name) : name, ' · ' + new Date(m.ts * 1000).toLocaleString());
  const meta = m.meta && el('div', 'meta', ...[
    el('span', 'cost', m.meta.cents ? (m.meta.shared ? '≈ ' : '') + cost(m.meta.cents) : m.meta.free ? 'free model' : 'cost not reported'),
    el('span', '', m.meta.model + (m.meta.effort ? ' · ' + m.meta.effort : '')),
    el('span', '', duration(m.meta.seconds)),
    m.meta.steps ? el('span', '', m.meta.steps + ' steps') : null,
    el('span', '', m.meta.account)].filter(Boolean));
  if (meta && m.meta.shared) meta.title = 'Other chats ran on this account at the same time, so their cost may be included.';
  head.append(btn('Reply', () => { setQuote(m.text); $('text').focus(); }, 'ghost'),
    btn('Copy', () => navigator.clipboard.writeText(m.text).then(() => note('Copied.', 'success')), 'ghost'));
  if (role === 'user') head.append(btn('Send again', () => reuse(m.text, true), 'ghost'), btn('Edit', () => reuse(m.text), 'ghost'));
  const bubble = auto('div', 'bubble');
  bubble.innerHTML = m.html; // escaped by the server
  bubble.querySelectorAll('a').forEach(a => { a.target = '_blank'; a.rel = 'noopener'; });
  bubble.querySelectorAll('pre').forEach(pre => {
    pre.append(btn('Copy', () => navigator.clipboard.writeText(pre.querySelector('code').textContent)
      .then(() => note('Copied.', 'success')), 'copy'));
  });
  const work = m.meta?.activity && activity(m.meta.activity);
  return el('div', 'msg ' + role, ...(role === 'agent' ? [el('div', 'agentbox', ...[head, bubble, work, meta].filter(Boolean))] : [head, bubble, work, meta].filter(Boolean)));
}

/* A new user's way to the first answer; gone once there is a chat. */
function guide(added) {
  const step = (text, done, current) => {
    const node = el('li', done ? 'done' : '', text, done ? el('span', 'sr-only', ' (done)') : null);
    if (current) node.setAttribute('aria-current', 'step');
    return node;
  };
  return el('ol', 'guide', step('Create your account', true), step('Add your Railway account', added, !added),
    step('Ask your first question', false, added));
}

/* The first screen of a new chat. */
const STARTERS = [['Deployments', 'Why did my last deployment fail?', 'retry'], ['Logs', 'Show the latest error logs', 'note'],
  ['Services', 'List my services and their status', 'box'], ['Costs', 'How much am I spending?', 'page']];
const greeting = hour => hour < 5 ? 'Working late' : hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
function emptyState() {
  const ready = state.accounts.length;
  const tiles = STARTERS.map(([label, text, name]) => {
    const tile = btn('', () => { $('text').value = text; grow(); $('text').focus(); }, 'starter');
    tile.append(el('span', 'mi', icon(name)), el('span', 'mt', el('b', '', text), el('small', '', label)));
    return tile;
  });
  const last = state.chats.filter(c => !c.archived).at(-1);
  const resume = last && btn('', () => openChat(last.id), 'resume');
  resume?.append(el('small', '', 'Continue where you left off'), auto('b', '', last.title || 'New chat'));
  const free = state.accounts.filter(a => !a.limited).length;
  return el('div', 'empty',
    el('header', 'hero', el('h2', '', 'What should Flaude do?'),
      el('p', '', greeting(new Date().getHours()) + (me ? ', ' + me.username : '') + '. '
        + (ready ? 'Ask about your deployments, logs or code, in Persian or English.'
          : 'Start by adding a Railway account on the Accounts page.')),
      ready ? Object.assign(el('a', 'badge', free + ' of ' + ready + ' accounts ready'), {href: '#accounts'}) : null),
    ready && state.chats.length ? null : guide(!!ready),
    resume,
    ready ? el('div', 'starters', ...tiles) : Object.assign(el('a', 'cta', 'Add an account'), {href: '#accounts'}));
}

const todoList = todos => el('ul', 'todos', ...todos.map(t =>
  el('li', t.status, el('span', 'mark ' + t.status), auto('span', '', t.text))));
const timelineOf = events => el('ol', 'timeline', ...events.map(e => el('li', e.kind,
  el('time', 'muted', new Date(e.ts * 1000).toLocaleTimeString()), auto('span', '', e.text))));

/* Everything the agent reported while working, kept with its answer. */
function activity(a) {
  const panel = el('details', 'activity', el('summary', '', 'Agent activity · ' + a.steps + ' steps · ' + a.events.length + ' events'),
    a.tools.length ? el('div', 'chips', ...a.tools.map(t => el('span', 'chip', t))) : null,
    a.todos.length ? todoList(a.todos) : null, timelineOf(a.events));
  panel.open = true;
  return panel;
}

async function drawFind() {
  const q = $('find').value.trim();
  if (!q) return drawChats();
  const data = await call('search?' + query({q}));
  if (data) $('chats').replaceChildren(...data.hits.map(h => chatButton(h, h.snippet)));
}
let showArchived = false;
const PAGE = 30;
let listed = PAGE; // how many chats the list shows
/* Newest first, under a heading for when each chat was started. */
function drawChats() {
  const midnight = new Date().setHours(0, 0, 0, 0) / 1000;
  const age = c => c.created >= midnight ? 'Today' : c.created >= midnight - 86400 ? 'Yesterday'
    : c.created >= midnight - 6 * 86400 ? 'This week' : 'Older';
  let group = '';
  const pinned = pins(), rank = c => pinned.includes(c.id) ? 0 : 1;
  const name = c => rank(c) ? age(c) : 'Pinned';
  const all = state.chats.filter(c => !c.archived || showArchived).reverse().sort((a, b) => rank(a) - rank(b));
  $('chats').replaceChildren(...all.slice(0, listed).flatMap(c => {
    const row = chatButton(c, (c.busy ? 'Working… ' : '') + (c.account || ''));
    if (c.busy) row.querySelector('small')?.prepend(el('span', 'busydot'));
    const title = name(c) === group ? null : el('div', 'group-title', group = name(c));
    return title ? [title, row] : [row];
  }));
  if (!state.chats.length) $('chats').replaceChildren(el('p', 'nochats', 'No chats yet. Write a message to start one.'));
  if (all.length > listed) $('chats').append(btn('Show older chats', () => { listed += PAGE; drawChats(); }, 'ghost'));
  const hidden = state.chats.filter(c => c.archived).length;
  if (hidden) $('chats').append(btn(showArchived ? 'Hide archived' : 'Show archived (' + hidden + ')',
    () => { showArchived = !showArchived; drawChats(); }, 'ghost'));
}

const cost = cents => '$' + (cents / 100).toFixed(2);
const duration = s => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');

/* Everything known about the running request. Rebuilt on each poll, keeping the reader's scroll. */
function drawLive(live) {
  const box = $('live');
  box.hidden = !live;
  if (!live) return box.replaceChildren();
  const old = box.querySelector('.timeline');
  const stick = !old || old.scrollHeight - old.scrollTop - old.clientHeight < 30;
  const top = old ? old.scrollTop : 0;
  const clock = el('span', 'clock', duration(Date.now() / 1000 - live.started));
  clock.dataset.since = live.started;
  const head = el('summary', '', el('span', 'pulse'), el('b', '', live.phase),
    el('span', 'muted', [live.cents ? cost(live.cents) : '', live.account, live.where, live.steps ? live.steps + ' steps' : ''].filter(Boolean).join(' · ')),
    clock);
  const timeline = timelineOf(live.events);
  const panel = el('details', 'progress', head,
    live.tools.length ? el('div', 'chips', ...live.tools.map(t => el('span', 'chip', t))) : null,
    live.todos.length ? todoList(live.todos) : null,
    timeline,
    live.text ? auto('div', 'partial', live.text) : null);
  // Open beside the chat on wide screens, one line on phones, until the reader chooses.
  panel.open = localStorage.progress ? localStorage.progress === 'open' : !phone.matches;
  head.onclick = () => { localStorage.progress = panel.open ? 'closed' : 'open'; savePrefs(); };
  box.replaceChildren(panel);
  timeline.scrollTop = stick ? timeline.scrollHeight : top;
}
setInterval(() => document.querySelectorAll('[data-since]').forEach(n =>
  n.textContent = duration(Date.now() / 1000 - n.dataset.since)), 1000);

function drawTyping(busy) {
  const node = $('log').querySelector('.typingrow');
  if (!busy) return node && node.remove();
  if (node) return;
  const atEnd = $('log').scrollHeight - $('log').scrollTop - $('log').clientHeight < 60;
  $('log').append(el('div', 'msg typingrow enter', el('div', 'typing', el('i'), el('i'), el('i'))));
  if (atEnd) $('log').scrollTop = $('log').scrollHeight;
}

function draw() {
  const current = state.current;
  if (!current) chat = null;
  showDraft();
  if (!$('find').value.trim()) drawChats();

  const names = state.accounts.map(a => a.name + (a.limited ? ':limited' : '') + (a.busy ? ':busy' : '')).join();
  const pinned = current && current.pin || '';
  const chosen = current ? pinned || current.account || '' : draftAccount;
  if (names + '|' + chat + '|' + chosen !== accountKey) {
    accountKey = names + '|' + chat + '|' + chosen;
    $('account').replaceChildren(new Option('Choose account', ''),
      ...state.accounts.map(a => {
        const option = new Option(a.name + (a.busy ? ' (busy: ' + a.busy + ')' : a.limited ? ' (at limit)' : ''), a.name);
        option.disabled = !!a.busy;
        return option;
      }));
    $('account').value = state.accounts.some(a => a.name === chosen && !a.busy) ? chosen : '';
  }

  drawPicker();
  $('title').textContent = current ? current.title || 'New chat' : 'New chat';
  $('where').textContent = current && current.account ? current.account + ' · ' + current.project + ' / ' + current.env : '';
  const messages = current ? current.messages : [];
  $('userstats').textContent = state.accounts.length + ' Railway accounts · ' + state.chats.length + ' chats';
  const key = JSON.stringify([chat, messages.length, !messages.length && !!state.accounts.length]);
  if (key !== drawn) {
    drawn = key;
    const nodes = messages.map(message);
    if (shown.chat === chat) nodes.slice(shown.count).forEach(node => {
      if (launched && node.classList.contains('user')) launched = false; // it flew in already
      else node.classList.add('enter');
    });
    const newest = messages.at(-1);
    if (shown.chat === chat && messages.length > shown.count && newest?.role === 'agent') window.announce?.(newest.text);
    shown = {chat, count: messages.length};
    if (messages.length) $('log').replaceChildren(...nodes);
    else $('log').replaceChildren(emptyState());
    // A chat opens at its newest message, the first screen at its heading.
    atEnd = !!messages.length;
    $('log').scrollTop = atEnd ? $('log').scrollHeight : 0;
  }
  drawTyping(!!(current && current.live));
  const spent = messages.reduce((n, m) => n + (m.meta?.cents || 0), 0);
  $('where').textContent = [$('where').textContent, spent ? 'this chat ' + cost(spent) : ''].filter(Boolean).join(' · ');
  syncSettings();
  const live = current && current.live;
  drawLive(live);
  $('approve').hidden = !(current && current.pending && !live);
  $('send').disabled = !!live;
  $('stop').hidden = !live && !(current && current.pending);

  const busy = new Set(state.chats.filter(c => c.busy).map(c => c.id));
  const finished = [...wasBusy].some(id => !busy.has(id));
  wasBusy = busy;
  if (finished && document.hidden && window.Notification && Notification.permission === 'granted')
    new Notification('Flaude answered');
}

async function refresh() {
  clearTimeout(timer);
  const asked = chat;
  try {
    const data = await api('state' + (asked ? '?chat=' + asked : ''));
    if (asked !== chat) return; // the user switched chats while this was loading
    state = data;
    show(true);
    draw();
    timer = setTimeout(refresh, wasBusy.size ? 2000 : 15000);
  } catch (error) {
    if (!$('app').hidden) timer = setTimeout(refresh, 5000);
  }
}

/* Railway takes up to 4 images; other files go as text. A request to it must stay under 1 MB. */
const MAX_IMAGES = 4, MAX_IMAGE_CHARS = 175000, MAX_TEXT_CHARS = 60000;
let files = [];

const base64 = blob => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(reader.result.split(',')[1]);
  reader.onerror = () => reject(reader.error);
  reader.readAsDataURL(blob);
});

async function readImage(file) {
  const small = !!prefs?.small_images;
  if (!small && file.size * 4 / 3 <= MAX_IMAGE_CHARS) return {name: file.name, type: file.type, data: await base64(file)};
  const bitmap = await createImageBitmap(file); // too large: scale down and save as JPEG
  const canvas = document.createElement('canvas');
  for (let side = small ? 800 : 2000; side > 300; side *= 0.8) {
    const scale = Math.min(1, side / Math.max(bitmap.width, bitmap.height));
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const context = canvas.getContext('2d');
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const data = (canvas.toDataURL('image/jpeg', 0.8)).split(',')[1];
    if (data.length <= MAX_IMAGE_CHARS) return {name: file.name, type: 'image/jpeg', data};
  }
  throw new Error('Image is too large');
}

async function readText(file) {
  if (file.size > MAX_TEXT_CHARS * 4) throw new Error('too large');
  let text = new TextDecoder('utf-8', {fatal: true}).decode(await file.arrayBuffer());
  if (text.includes('\0')) throw new Error('binary');
  if (prefs?.trim_files && text.length > 10000) text = text.slice(0, 5000) + '\n[...]\n' + text.slice(-5000);
  return {name: file.name, text};
}

async function addFiles(list) {
  for (const file of list) {
    const image = /^image\/(png|jpeg|gif|webp)$/.test(file.type);
    try {
      if (image && files.filter(f => f.data).length >= MAX_IMAGES) { note('At most ' + MAX_IMAGES + ' images.'); continue; }
      const item = image ? await readImage(file) : await readText(file);
      if (!image && files.reduce((n, f) => n + (f.text || '').length, item.text.length) > MAX_TEXT_CHARS) {
        note(file.name + ': text files may have ' + MAX_TEXT_CHARS + ' characters in total.');
        continue;
      }
      files.push(item);
    } catch (error) {
      note(file.name + ' cannot be sent. Only images and text files (up to ' + MAX_TEXT_CHARS + ' characters) are accepted.');
    }
  }
  drawFiles();
}

function drawFiles() {
  $('files').hidden = !files.length;
  $('files').replaceChildren(...files.map(f => btn(f.name + ' ✕', () => {
    files = files.filter(other => other !== f);
    drawFiles();
  })));
}

/* The box grows with its text, up to the max-height of the style sheet. */
function grow() {
  const box = $('text');
  box.style.height = 'auto';
  box.style.height = box.scrollHeight + 'px';
  // Every change of the box ends here, typed or filled in by a button.
  if (boxChat !== undefined) setDraft(boxChat, box.value);
}

let sending = false;
async function send() {
  const text = $('text').value.trim();
  if ((!text && !quote && !files.length) || $('send').disabled || sending) return;
  if (state?.accounts.length && !$('account').value) {
    note('Choose an account first.', 'error');
    return $('picker').querySelector('button:not(:disabled)')?.focus();
  }
  sending = true;
  busy($('send'), true);
  const sent = files, draft = $('text').value, from = chat;
  // Show the message at once, flying up from the box.
  $('send').classList.add('fly');
  setTimeout(() => $('send').classList.remove('fly'), 700);
  $('log').querySelector('.empty')?.remove();
  const early = el('div', 'msg user enter', auto('div', 'bubble line', text || quote || 'Attached files'));
  $('log').append(early);
  $('log').scrollTop = $('log').scrollHeight;
  $('text').value = '';
  grow();
  const quoted = quote;
  const data = await call('ask', {chat, text: draft.trim(), quote: quoted, account: $('account').value, files: sent, settings: prefsChat === chat ? prefs : null});
  sending = false;
  busy($('send'), false);
  if (!data) { // give the draft back, to the chat it was written in
    early.remove();
    if (boxChat !== from) return setDraft(from, draft + (localStorage[draftKey(from)] || ''));
    $('text').value = draft + $('text').value;
    return grow();
  }
  // What was sent leaves the box; anything added meanwhile stays.
  const own = boxChat === from ? {files, quote} : kept.get(from) || {files: [], quote: ''};
  const rest = {files: own.files.filter(f => !sent.includes(f)), quote: own.quote === quoted ? '' : own.quote};
  if (boxChat === from) {
    files = rest.files;
    setQuote(rest.quote);
    drawFiles();
  } else kept.set(from, rest);
  if (from === null) { // the new chat now has a number: the rest of its box moves there
    draftAccount = '';
    setDraft(data.chat, localStorage[draftKey(null)]);
    setDraft(null, '');
    kept.delete(null);
  }
  if (chat !== from) return; // the user opened another chat meanwhile
  launched = true;
  if (from === null) {
    shown = {chat: data.chat, count: 0};
    boxChat = data.chat;
  }
  openChat(data.chat);
}
async function onChat(path, extra) {
  const data = await call(path, {chat, ...extra});
  if (data) refresh();
  return data;
}
/* ---------------- model and cost settings ---------------- */

let savedNote = '', prefsChat = null, prefs = null, offer = null, offerKey = null;
const EFFORTS = ['none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'];
const rank = e => { const i = EFFORTS.indexOf(e); return i < 0 ? EFFORTS.length : i; };
const engine = () => prefs?.engine === 'opencode' ? 'opencode' : 'railway';
/* Each agent has its own list, so each keeps its own model and effort. */
const modelKey = () => engine() === 'opencode' ? 'box_model' : 'model';
const effortKey = () => engine() === 'opencode' ? 'box_effort' : 'effort';
let offerAt = 0;
const currentModel = () => offer?.models.find(m => m.id === (prefs[modelKey()] || offer.defaultModel));
const efforts = () => [...(currentModel()?.reasoningEfforts || [])].sort((a, b) => rank(a) - rank(b));

function syncSettings() {
  const owner = state.current?.id || null; // each chat has its own settings
  if (!prefs || owner !== prefsChat) {
    const {note, ...rest} = state.settings; // the saved text is only written by its Save button
    prefs = rest;
    prefsChat = owner;
    $('usernote').value = $('usernote').dataset.saved = savedNote = note;
    drawSkills(); // the switches must not wait for the model list
    if (offer) drawSettings();
  }
  const key = engine() + '|' + $('account').value + '|' + state.accounts.map(a => a.name + a.limited).join();
  // A server that is not ready yet is asked again, so its models appear on their own.
  const waiting = offer?.state && offer.state !== 'ready' && Date.now() - offerAt > 10000;
  if (offerKey && offerKey.split('|')[0] !== engine()) offer = offerKey = null; // another chat, another agent
  if (key !== offerKey || waiting) loadModels(key);
  else drawSettings();
  drawEngine();
}
async function loadModels(key) {
  offerKey = key;
  offerAt = Date.now();
  const data = await call('models?' + query({account: $('account').value, engine: engine()}));
  if (key !== offerKey) return;
  offer = data || null;
  if (!data) offerKey = null; // try again on the next poll
  drawSettings();
}
function options(select, rows, value) {
  const signature = JSON.stringify(rows);
  if (select.dataset.rows !== signature) {
    select.dataset.rows = signature;
    select.replaceChildren(...rows.map(([id, label]) => new Option(label, id)));
  }
  select.value = value;
}
function drawSettings() {
  const models = offer?.models || [];
  const fallback = models.find(m => m.id === offer.defaultModel);
  const rows = [['', 'Default' + (fallback ? ' (' + fallback.displayName + ')' : ' model')],
    ...models.map(m => [m.id, m.displayName + ' · ' + m.provider])];
  const picked = prefs[modelKey()] || '';
  if (picked && !models.some(m => m.id === picked)) rows.push([picked, picked]);
  options($('model'), rows, picked);
  const levels = efforts();
  options($('effort'), [['', 'Default effort'], ...levels.map(e => [e, e[0].toUpperCase() + e.slice(1)])], levels.includes(prefs[effortKey()]) ? prefs[effortKey()] : '');
  $('effort').disabled = !levels.length;
  $('handoff').value = prefs.handoff;
  const box = $('usernote');
  noteState();
  for (const [key] of SAVERS) $(key).checked = !!prefs[key];
  drawSkills();
  $('fresh').value = prefs.fresh || 0;
  $('cap').value = prefs.cap || 0;
  $('words').value = prefs.words || 0;
  $('saverhint').textContent = offer?.error || (engine() === 'opencode'
    ? 'Free models need no key. Do not send them secrets.'
    : 'Changing the model in a running chat starts a new agent session.');
  drawEngine();
  const preset = prefs.handoff === 'minimal' && prefs.concise ? 'saver'
    : prefs.handoff === 'balanced' && !prefs.concise ? 'balanced'
    : prefs.handoff === 'full' && !prefs.concise ? 'full' : '';
  document.querySelectorAll('[data-preset]').forEach(b => b.classList.toggle('on', b.dataset.preset === preset));
  const on = SAVERS.filter(([key]) => prefs[key]).length + (prefs.fresh ? 1 : 0) + (prefs.cap ? 1 : 0) + (prefs.words ? 1 : 0)
    + (['minimal', 'none', 'prompt'].includes(prefs.handoff) ? 1 : 0);
  $('levelbar').style.width = on / (SAVERS.length + 4) * 100 + '%';
  $('leveltext').textContent = on + ' of ' + (SAVERS.length + 4) + ' saving options on';
  $('savingsbutton').title = 'Usage savings for all chats: ' + ({saver: 'Max saver', balanced: 'Balanced', full: 'Full power'}[preset] || 'Custom');
}
/* The switches that lower usage. The first one is already in the page. */
const SAVER_GROUPS = {
  'Answers': [['concise', 'Short, focused answers'], ['brief_code', 'Only changed lines of code', 'No long explanations'],
    ['no_repeat', 'No repeating back', 'Request, code and logs are not quoted'], ['no_narration', 'No plan or progress text'],
    ['english', 'Answer in English', 'Uses fewer tokens than Persian']],
  'Work': [['low_effort', 'Low reasoning effort', 'Unless the chat has its own level'], ['no_tools', 'Answer without tools when possible', 'Best for questions'], ['minimal_change', 'Smallest possible change'],
    ['ask_first', 'Ask before unclear work', 'Avoids doing the wrong thing'], ['stop_early', 'Stop after two failures'],
    ['no_checks', 'Skip builds, tests and screenshots', 'Changes are not verified'],
    ['no_watch', 'Do not watch deployments'], ['no_subagents', 'No extra agents']],
  'Reading': [['idle_fresh', 'Fresh session after an idle hour', 'Old history is not read again in full'], ['focused', 'Read only what is needed', 'No re-reading of files'], ['short_output', 'Short logs and output'],
    ['no_web', 'No web or docs search'], ['no_history', 'No git history']],
  'Attachments': [['small_images', 'Shrink attached images', 'Applies to images added from now on'],
    ['trim_files', 'Trim long text files', 'Keeps the start and end, 10,000 characters']]};
const SAVERS = Object.values(SAVER_GROUPS).flat();
for (const [title, rows] of Object.entries(SAVER_GROUPS)) {
  $('savers').append(el('div', 'group-title', title), ...rows.map(([key, label, hint]) => {
    const input = el('input', 'switch');
    input.type = 'checkbox';
    input.id = key;
    return el('label', 'toggle', el('span', '', label, hint ? el('small', '', hint) : null), input);
  }));
}
/* Skills the agent reads from GitHub, on their own page. */
const SKILLS = [['skill_superpowers', 'Superpowers', 'Plan, debug and test before finishing'],
  ['skill_frontend', 'Frontend Design', 'Interface design by Anthropic'],
  ['skill_uiux', 'UI/UX Pro Max', 'Colors, fonts and design systems'],
  ['skill_browser', 'Agent Browser', 'Try websites in a browser'], ['skill_find', 'Find Skills', 'Look for more skills'],
  ['skill_railway', 'Use Railway', 'Services, deployments and databases, by Railway'],
  ['skill_webtest', 'Web App Testing', 'Test web apps with Playwright'],
  ['skill_mcp', 'MCP Builder', 'Build MCP servers'],
  ['skill_postgres', 'Postgres Best Practices', 'Queries and schemas, by Supabase'],
  ['skill_react', 'React Best Practices', 'Fast React and Next.js code, by Vercel'],
  ['skill_creator', 'Skill Creator', 'Write and improve skills, by Anthropic'],
  ['skill_review', 'Security Review', 'Check changes for security holes, by Trail of Bits'],
  ['skill_deps', 'Dependency Audit', 'Find risky packages, by Trail of Bits'],
  ['skill_edges', 'Sharp Edges', 'Spot APIs and settings that are easy to misuse, by Trail of Bits'],
  ['skill_python', 'Modern Python', 'uv, ruff and ty setup, by Trail of Bits']];
$('skills').append(...SKILLS.map(([key, label, hint]) => {
  const input = el('input', 'switch');
  input.type = 'checkbox';
  input.id = key;
  return el('label', 'skillcard', el('span', 'grow', el('b', '', label), el('small', 'muted block', hint)), input);
}));
function drawSkills() {
  for (const [key] of SKILLS) $(key).checked = !!prefs?.[key];
  $('skillcount').textContent = SKILLS.filter(([key]) => prefs?.[key]).length + ' of ' + SKILLS.length + ' on';
}
/* The text that goes to every new agent. */
function noteState() {
  const box = $('usernote'), dirty = box.value.trim() !== (box.dataset.saved || '');
  $('savenote').disabled = !dirty;
  $('notestate').textContent = dirty ? 'Not saved yet' : box.dataset.saved ? 'Saved'
    : prefs?.handoff === 'prompt' ? 'Empty: only your message is sent' : '';
}
async function saveNote() {
  if (!prefs) return;
  const owner = prefsChat;
  const data = await call('settings', {chat: owner, note: $('usernote').value.trim()});
  if (!data || owner !== prefsChat) return; // another chat is open now
  savedNote = data.settings.note;
  $('usernote').value = $('usernote').dataset.saved = savedNote;
  noteState();
}
function drawEngine() {
  const box = engine() === 'opencode', at = offer?.state;
  document.querySelectorAll('[data-engine]').forEach(b => b.setAttribute('aria-pressed', b.dataset.engine === engine()));
  $('boxpane').hidden = !box;
  if (!box) return;
  $('boxstate').textContent = !$('account').value ? 'Choose an account first.'
    : at === 'ready' ? 'OpenCode is running in this account. It uses Railway compute while it runs.'
    : at === 'starting' ? 'OpenCode is starting. This takes a few minutes the first time.'
    : at === 'missing' ? 'OpenCode is not set up in this account yet. Your first message sets it up.' : '';
  $('boxsetup').hidden = at !== 'missing' || !$('account').value;
  $('boxkeys').hidden = at !== 'ready';
}
async function chooseEngine(name) {
  if (!prefs) return note('Still loading, try again.');
  if (name === engine()) return;
  offer = offerKey = null; // the other agent has its own models
  setPrefs({engine: name});
  syncSettings();
}
async function boxRequest(button, extra) {
  busy(button, true);
  const data = await call('box', {account: $('account').value, ...extra});
  busy(button, false);
  if (data) { offerKey = null; syncSettings(); }
  return data;
}
function setPrefs(change) {
  Object.assign(prefs, change);
  drawSettings();
  call('settings', {chat: prefsChat, ...change});
}
/* Presets leave the model alone: Railway does not say what each one costs. */
function usePreset(name) {
  const all = on => Object.fromEntries(SAVERS.map(([key]) => [key, on]));
  setPrefs({saver: {...all(true), english: false, words: 150, handoff: 'minimal', fresh: 6},
    balanced: {...all(false), words: 0, handoff: 'balanced', fresh: 0},
    full: {...all(false), words: 0, handoff: 'full', fresh: 0}}[name]);
}

/* ---------------- accounts ---------------- */

const money = n => '$' + Number(n).toFixed(2);
const day = value => value ? new Date(value).toLocaleDateString() : '—';
const moment = seconds => seconds ? new Date(seconds * 1000).toLocaleString() : '—';

function usageBlock(w) {
  const a = w.agent;
  if (!a) return null;
  const used = a.totalUsedCents / 100, limit = a.hardLimitCents != null ? a.hardLimitCents / 100 : null;
  const percent = limit ? Math.min(100, Math.round(used / limit * 100)) : 0;
  const fill = el('i');
  fill.style.width = percent + '%';
  return el('div', 'agentuse', el('div', 'row', auto('small', 'grow muted', w.name),
      el('b', '', money(used) + (limit != null ? ' / ' + money(limit) : ''))),
    el('div', 'meter', fill),
    el('small', 'muted', (limit != null ? money(Math.max(0, limit - used)) + ' left · ' : '') + 'resets ' + day(a.billingPeriodEnd)));
}

let accData = null;
/* A page that could not load says why and offers to try again. */
function failed(box, what, retry) {
  box.replaceChildren(el('div', 'error-state', el('b', '', 'Could not load ' + what),
    el('p', 'muted', 'Check your connection, then try again.'), btn('Try again', retry, 'primary')));
}
const skeletons = count => Array.from({length: count}, () => el('span', 'skeleton'));
async function loadAccounts(fresh) {
  if (!accData) $('acclist').replaceChildren(...skeletons(2));
  const data = await call('accounts' + (fresh ? '?fresh=1' : ''));
  if (!data) return accData ? undefined : failed($('acclist'), 'your accounts', () => loadAccounts(fresh));
  accData = data;
  drawAccounts();
}
const accState = a => a.limited || a.exhausted ? 'limited' : a.running ? 'running' : 'ready';
async function changeAccount(name, fields) {
  if (await call('account', {name, ...fields})) { loadAccounts(); refresh(); }
}
/* What the agent can still spend: the plan's balance does not follow agent usage, so its limit counts too. */
const credit = w => {
  const balance = w.billing?.remainingUsageCreditBalance, used = w.agent;
  if (used?.hardLimitCents == null) return balance;
  const left = Math.max(0, used.hardLimitCents - used.totalUsedCents) / 100;
  return typeof balance === 'number' ? Math.min(balance, left) : left;
};

/* The user chooses the account: for a chat without one, and again after a limit. */
let pickerKey = '', draftAccount = ''; // the choice for a chat that has no number yet
function drawPicker() {
  const current = state.current, waiting = !!current?.choose;
  const show = !current?.live && !!state.accounts.length && (waiting || !current?.account || !$('account').value);
  $('picker').hidden = !show;
  const key = show ? JSON.stringify([chat, current?.choose, $('account').value, state.accounts]) : '';
  if (key === pickerKey) return;
  pickerKey = key;
  if (!show) return;
  const rows = state.accounts.map(a => {
    const left = el('small', 'muted', '');
    const row = btn('', async () => {
      if (!waiting) { // used when the message is sent
        $('account').value = a.name;
        $('account').onchange();
        return drawPicker();
      }
      row.disabled = true;
      if (await call('choose', {chat: current.id, account: a.name})) refresh();
      else row.disabled = false;
    }, 'choice');
    row.append(auto('b', 'grow', a.name), left, el('small', a.busy || a.limited ? 'warn' : 'muted',
      a.busy ? 'Busy in “' + a.busy + '”' : a.limited ? 'Reported a limit' : current?.choose?.failed === a.name ? 'Used last' : 'Free'));
    if (!waiting) row.setAttribute('aria-pressed', $('account').value === a.name);
    row.disabled = !!a.busy;
    return {name: a.name, left, row};
  });
  $('picker').replaceChildren(el('b', '', waiting ? 'Which account should continue?' : 'Which account should this chat use?'),
    ...rows.map(r => r.row));
  call('accounts').then(data => data?.accounts.forEach(a => {
    const credits = a.workspaces.map(credit).filter(v => typeof v === 'number'), found = rows.find(r => r.name === a.name);
    if (found && credits.length) found.left.textContent = money(credits.reduce((n, v) => n + v, 0)) + ' left';
  }));
}

const ICONS = {
  box: 'M4 7h16v13H4zM3 4h18v3H3zM9 11h6',
  up: 'M12 19V5M6 11l6-6 6 6', down: 'M12 5v14M6 13l6 6 6-6',
  rename: 'M4 20h4L19 9l-4-4L4 16zM13.500 6.500l4 4', note: 'M6 3h9l4 4v14H6zM9 12h7M9 16h5',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1', retry: 'M20 12a8 8 0 1 1-2.300-5.600M20 3v5h-5',
  remove: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13',
  pin: 'M9 4h6l-1 6 3 3v2H7v-2l3-3zM12 15v6', next: 'M5 12h14M13 6l6 6-6 6', page: 'M6 3h9l4 4v14H6zM10 11l-2 3 2 3M14 11l2 3-2 3'};
function icon(name) {
  const box = document.createElement('span');
  box.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[name]}"/></svg>`;
  return box.firstChild;
}
function action(name, label, run, cls) {
  const node = btn('', run, 'actbtn ' + (cls || ''));
  node.append(icon(name), el('span', '', label));
  node.title = label;
  return node;
}

function accountCard(a, index, count) {
  const status = accState(a);
  const move = (step, name, label) => {
    const node = action(name, label, () => changeAccount(a.name, {move: step}), 'icononly');
    node.setAttribute('aria-label', label);
    node.disabled = step < 0 ? index === 0 : index === count - 1;
    return node;
  };
  const edit = async (key, title) => {
    const value = await dialog(title, a[key]);
    if (value !== null) changeAccount(a.name, {[key]: value});
  };
  const credits = a.workspaces.map(credit).filter(v => typeof v === 'number');
  const fact = (label, value) => el('span', '', el('small', '', label), el('b', '', value));
  const problem = a.last_error;
  const name = a.label || a.full_name || a.name;
  const more = el('details', 'accmore', el('summary', '', 'Details'),
    el('div', 'facts', fact('Chats', a.chats), fact('Requests', a.requests),
      fact('Added', day(a.added && a.added * 1000)), fact('Last used', moment(a.last_used))),
    el('div', 'actions',
      action('rename', 'Rename', () => edit('label', 'Display name')),
      action('note', 'Note', () => edit('note', 'Note')),
      action('copy', 'Copy email', () => navigator.clipboard.writeText(a.email || '').then(() => note('Copied.', 'success'))),
      a.limited ? action('retry', 'Clear limit mark', () => changeAccount(a.name, {unblock: true})) : null,
      action('remove', 'Remove', async () => await sure('Remove account ' + a.name + '?') && changeAccount(a.name, {delete: true}), 'remove')));
  // The list is redrawn after every change: what was open stays open.
  more.open = openAccounts.has(a.name);
  more.ontoggle = () => openAccounts[more.open ? 'add' : 'delete'](a.name);
  const card = el('article', 'account ' + status,
    el('div', 'rank', move(-1, 'up', 'Move up'), el('b', '', String(index + 1)), move(1, 'down', 'Move down')),
    el('div', 'accbody',
      el('div', 'acctop',
        el('div', 'grow', auto('h2', '', name), el('div', 'muted ltr', a.email || ''),
          el('div', 'badges', el('span', 'status', {limited: 'At limit', running: a.running + ' running', ready: 'Ready'}[status]))),
        el('div', 'balance', el('b', '', credits.length ? money(credits.reduce((n, v) => n + v, 0)) : '—'), el('small', '', 'credits left'))),
      a.note ? auto('div', 'accnote', a.note) : null,
      ...a.workspaces.map(usageBlock),
      a.error ? el('div', 'alert', a.error) : null,
      problem ? el('div', 'alert', problem) : null,
      more));
  return card;
}

let accFilter = 'all';
const openAccounts = new Set();
function drawAccounts() {
  if (!accData) return;
  const rows = accData.accounts;
  const spaces = rows.flatMap(a => a.workspaces);
  const stats = (label, value) => el('div', 'tile', el('span', '', label), el('b', '', value));
  $('totals').replaceChildren(...rows.length ? [
    stats('Ready', rows.filter(a => accState(a) !== 'limited').length + ' / ' + rows.length),
    stats('Credits left', money(spaces.reduce((n, w) => n + (credit(w) || 0), 0))),
    stats('Agent usage', money(spaces.reduce((n, w) => n + (w.agent?.totalUsedCents || 0), 0) / 100))] : []);
  document.querySelectorAll('[data-filter]').forEach(b => b.querySelector('b').textContent =
    rows.filter(a => b.dataset.filter === 'all' || accState(a) === b.dataset.filter).length || '');
  const q = $('accfind').value.trim().toLowerCase();
  const by = {name: (a, b) => a.name.localeCompare(b.name), used: (a, b) => (b.last_used || 0) - (a.last_used || 0),
    requests: (a, b) => b.requests - a.requests}[$('accsort').value];
  const shownRows = rows.filter(a => (accFilter === 'all' || accState(a) === accFilter)
    && [a.name, a.label, a.email, a.full_name, a.note].join(' ').toLowerCase().includes(q));
  if (by) shownRows.sort(by);
  $('acclist').replaceChildren(...shownRows.map(a => accountCard(a, rows.indexOf(a), rows.length)));
  if (!shownRows.length) $('acclist').replaceChildren(el('div', 'empty-state',
    el('b', '', rows.length ? 'Nothing matches' : 'No accounts yet'),
    el('p', 'muted', rows.length ? 'Change the search or filter.' : 'Paste an account token above to start chatting.')));
}
$('accfind').oninput = drawAccounts;
$('accsort').onchange = drawAccounts;
document.querySelectorAll('[data-filter]').forEach(b => b.onclick = () => {
  accFilter = b.dataset.filter;
  document.querySelectorAll('[data-filter]').forEach(o => o.classList.toggle('on', o === b));
  drawAccounts();
});
document.querySelectorAll('[data-days]').forEach(b => b.onclick = () => {
  costDays = Number(b.dataset.days);
  costRows = 10;
  document.querySelectorAll('[data-days]').forEach(o => o.classList.toggle('on', o === b));
  loadCosts();
});
$('showtoken').onclick = () => $('token').classList.toggle('secret');
$('pastetoken').onclick = async () => {
  try { $('token').value = (await navigator.clipboard.readText()).trim(); }
  catch { note('The browser did not allow pasting.', 'error'); }
};

/* ---------------- costs ---------------- */

let costDays = 30, costData = null, costSort = {key: 'ts', down: true}, costRows = 10, costAccount = '';
async function loadCosts() {
  const asked = costDays;
  if (!costData) $('ledger').replaceChildren(...skeletons(2));
  const data = await call('costs?days=' + asked);
  if (asked !== costDays) return;
  if (!data) return failed($('ledger'), 'your costs', loadCosts);
  costData = data;
  drawCosts();
}
/* The single requests, sortable by any column and shown ten at a time. */
function costTable() {
  const {key, down} = costSort;
  const rows = costData.recent.filter(r => !costAccount || r.account === costAccount).sort((a, b) => ((a[key] ?? -1) > (b[key] ?? -1) ? 1 : -1) * (down ? -1 : 1));
  const head = [['ts', 'When'], ['title', 'Chat'], ['account', 'Account'], ['cents', 'Cost']].map(([id, label]) => {
    const cell = el('th', '', btn(label, () => { costSort = {key: id, down: key === id ? !down : true}; drawCosts(); }, 'ghost'));
    if (key === id) cell.setAttribute('aria-sort', down ? 'descending' : 'ascending');
    return cell;
  });
  const body = rows.slice(0, costRows).map(r => el('tr', '', el('td', '', new Date(r.ts * 1000).toLocaleDateString()),
    auto('td', '', r.title), el('td', '', r.account), el('td', '', r.cents == null ? '—' : cost(r.cents))));
  return el('div', 'costtable', el('table', '', el('thead', '', el('tr', '', ...head)), el('tbody', '', ...body)),
    rows.length > costRows ? btn('Show more', () => { costRows += 10; drawCosts(); }, 'ghost') : null);
}
function drawCosts() {
  const data = costData;
  const tile = (label, value) => el('div', 'tile', el('span', '', label), el('b', '', value));
  $('costtotals').replaceChildren(tile('Spent in ' + costDays + ' days', cost(data.cents)), tile('Requests', data.requests),
    tile('Average per request', data.requests > data.unknown ? cost(data.cents / (data.requests - data.unknown)) : '—'));
  if (!data.requests) return $('ledger').replaceChildren(el('div', 'empty-state', el('b', '', 'No costs yet'),
    el('p', 'muted', 'Each finished request is added here.')));
  if (!data.accounts.some(a => a.account === costAccount)) costAccount = '';
  const top = Math.max(1, ...data.days.map(d => d.cents));
  const highest = 'Highest day: ' + cost(top);
  const readout = el('small', 'muted', highest);
  const bars = data.days.map(d => {
    const bar = el('i');
    bar.style.height = d.cents / top * 100 + '%';
    const column = el('li', '', bar);
    column.title = d.day + ': ' + cost(d.cents);
    column.setAttribute('aria-label', column.title);
    // Pointing at a day, or reaching it with the keyboard, names it above the chart.
    column.tabIndex = 0;
    column.onpointerenter = column.onfocus = () => readout.textContent = column.title;
    column.onpointerleave = column.onblur = () => readout.textContent = highest;
    return column;
  });
  const most = Math.max(1, ...data.accounts.map(a => a.cents));
  const byAccount = data.accounts.map(a => {
    const fill = el('i');
    fill.style.width = a.cents / most * 100 + '%';
    const row = btn('', () => { costAccount = costAccount === a.account ? '' : a.account; costRows = 10; drawCosts(); }, 'agentuse');
    row.setAttribute('aria-pressed', costAccount === a.account);
    row.append(el('span', 'row', auto('b', 'grow', a.account),
      el('span', 'muted', a.requests + ' requests, ' + cost(a.cents))), el('span', 'meter', fill));
    return row;
  });
  $('ledger').replaceChildren(
    el('section', 'ledger days', el('div', 'row', el('h2', 'grow', 'By day'), readout),
      el('ol', 'chart', ...bars), el('div', 'row', el('small', 'muted grow', data.days[0].day), el('small', 'muted', data.days.at(-1).day))),
    el('section', 'ledger byaccount', el('h2', '', 'By account'), el('small', 'muted', 'Choose an account to filter the requests.'),
      ...byAccount, data.unknown ? el('small', 'muted', data.unknown + ' requests had no reported cost.') : ''),
    el('section', 'ledger requests', el('h2', '', costAccount ? 'Requests of ' + costAccount : 'Requests'), costTable()));
}

/* ---------------- navigation and events ---------------- */

function route() {
  const page = ['#accounts', '#costs', '#skills', '#style'].includes(location.hash) ? location.hash.slice(1) : 'chat';
  $('app').dataset.view = page; // the chat library only stands beside the chat
  document.querySelectorAll('.page').forEach(p => p.hidden = p.id !== 'page-' + page);
  document.querySelectorAll('[data-page]').forEach(a => a.classList.toggle('on', a.dataset.page === page));
  document.querySelector('#rail .listbtn').classList.toggle('on', page === 'chat');
  $('runopts').hidden = $('savings').hidden = true;
  $('side').classList.remove('open');
  if ($('app').hidden) return;
  if (page === 'accounts') loadAccounts();
  if (page === 'costs') loadCosts();
}
/* ---------------- the signed-in user ---------------- */

/* What follows the user to every browser. */
const PREF_KEYS = ['theme', 'accent', 'look', 'folded', 'progress', 'pins', 'prompts'];
const localPrefs = () => Object.fromEntries(PREF_KEYS.filter(k => localStorage[k] !== undefined).map(k => [k, localStorage[k]]));
let prefsTimer;
function savePrefs() {
  if (!me) return;
  clearTimeout(prefsTimer);
  prefsTimer = setTimeout(flushPrefs, 500);
}
function flushPrefs() {
  clearTimeout(prefsTimer);
  prefsTimer = null;
  return call('prefs', localPrefs());
}
/* Closing the page right after a change must not lose it. */
window.addEventListener('pagehide', () => prefsTimer && fetch('/api/prefs', {method: 'POST', keepalive: true,
  headers: {'Content-Type': 'application/json', 'X-Requested-With': 'railway-web'}, body: JSON.stringify(localPrefs())}));

function applyPrefs(user) {
  const other = localStorage.owner && localStorage.owner !== user.username;
  const saved = Object.keys(user.prefs).length > 0;
  if (other) { localStorage.removeItem('chat'); chat = null; }
  if (other || saved) {
    PREF_KEYS.forEach(k => localStorage.removeItem(k));
    Object.entries(user.prefs).forEach(([k, v]) => localStorage[k] = v);
  }
  localStorage.owner = user.username;
  $('app').classList.toggle('folded', !!localStorage.folded);
  loadLook();
  window.drawPrompts?.();
}

let signingUp = false;
function authMode(signup) {
  signingUp = signup;
  document.querySelectorAll('[data-auth]').forEach(b => b.classList.toggle('on', (b.dataset.auth === 'signup') === signup));
  $('again').hidden = $('passhint').hidden = !signup;
  $('authtitle').textContent = signup ? 'Create your account' : 'Welcome back';
  $('authsub').textContent = signup ? 'Your chats and Railway accounts stay private to you.' : 'Sign in to your chats and Railway accounts.';
  $('password2').required = signup;
  $('password').autocomplete = signup ? 'new-password' : 'current-password';
  $('password').minLength = signup ? 8 : 0;
  $('authgo').textContent = signup ? 'Create account' : 'Sign in';
  $('autherror').hidden = true;
}
async function showSignIn() {
  if (!$('signin').hidden) return;
  clearTimeout(timer);
  show(false);
  authMode(signingUp);
}

function drawUser() {
  const letter = me.username[0].toUpperCase();
  $('userletter').textContent = $('userletter2').textContent = letter;
  $('username-label').textContent = $('username2').textContent = me.username;
  $('usersince').textContent = 'Member since ' + new Date(me.created * 1000).toLocaleDateString();
  for (const [name, value] of Object.entries(me.counts)) $('count-' + name).textContent = value;
}
function closeUserMenu() {
  $('usermenu').hidden = true;
  $('passwordform').hidden = true;
  $('userbutton').setAttribute('aria-expanded', 'false');
}
$('userbutton').onclick = async () => {
  if (!$('usermenu').hidden) return closeUserMenu();
  drawUser();
  $('usermenu').hidden = false;
  $('userbutton').setAttribute('aria-expanded', 'true');
  const fresh = await call('me');
  if (fresh) { me = fresh; drawUser(); }
};
document.addEventListener('click', e => {
  if (!e.target.closest('#usermenu, #userbutton') || e.target.closest('#usermenu a, #exportall, #notify')) closeUserMenu();
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeUserMenu(); });
$('passwordtoggle').onclick = () => $('passwordform').hidden = !$('passwordform').hidden;
$('passwordform').onsubmit = async e => {
  e.preventDefault();
  if (await call('password', {old: $('oldpass').value, new: $('newpass').value})) { e.target.reset(); closeUserMenu(); }
};
async function start() {
  try { me = await api('me'); }
  catch (error) {
    if ($('signin').hidden && $('app').hidden) { note(error.message, 'error'); setTimeout(start, 5000); }
    return;
  }
  applyPrefs(me);
  drawUser();
  if (!Object.keys(me.prefs).length) savePrefs();
  await refresh();
  if (!$('app').hidden) route();
}

$('showpass').onclick = () => {
  const shown = $('password').type === 'password';
  $('password').type = $('password2').type = shown ? 'text' : 'password';
  $('showpass').textContent = shown ? 'Hide' : 'Show';
  $('showpass').setAttribute('aria-pressed', shown);
};
document.querySelectorAll('[data-auth]').forEach(b => b.onclick = () => authMode(b.dataset.auth === 'signup'));
$('signin').onsubmit = async e => {
  e.preventDefault();
  const fail = text => { $('autherror').textContent = text; $('autherror').hidden = false; };
  if (signingUp && $('password').value !== $('password2').value) return fail('The two passwords are different.');
  busy($('authgo'), true);
  try {
    await api(signingUp ? 'signup' : 'signin', {username: $('username').value, password: $('password').value});
    location.reload(); // start clean: nothing of an earlier user stays in the page
  } catch (error) { fail(error.message); }
  busy($('authgo'), false);
};
$('signout').onclick = async () => {
  if (prefsTimer) await flushPrefs();
  if (!await call('signout', {})) return;
  [...PREF_KEYS, 'chat', 'owner'].forEach(k => localStorage.removeItem(k));
  location.reload();
};
$('add').onsubmit = async e => {
  e.preventDefault();
  $('adderror').hidden = true;
  busy($('addgo'), true);
  $('addgo').textContent = 'Checking the token…';
  try {
    const data = await api('accounts', {token: $('token').value});
    $('add').reset();
    note(data.note);
    await refresh();
    loadAccounts(true);
  } catch (error) {
    $('adderror').textContent = error.message;
    $('adderror').hidden = false;
  }
  busy($('addgo'), false);
  $('addgo').textContent = 'Add';
};
$('refreshusage').onclick = () => loadAccounts(true);
$('new').onclick = () => { location.hash = '#chat'; openChat(null); $('text').focus(); };
/* The sidebar opens and closes: an overlay on phones, a column that can be folded on wide screens. */
const phone = matchMedia('(max-width:760px)');
function toggleList() {
  if (['#accounts', '#costs', '#skills', '#style'].includes(location.hash)) { // go to the chats, with the list open
    history.pushState(null, '', '#chat');
    route();
    if (phone.matches) return $('side').classList.add('open');
    if (!$('app').classList.contains('folded')) return;
  }
  if (phone.matches) return $('side').classList.toggle('open');
  localStorage.folded = $('app').classList.toggle('folded') ? '1' : '';
  savePrefs();
}
document.querySelectorAll('.listbtn').forEach(b => b.onclick = toggleList);
document.addEventListener('click', e => {
  if (!e.target.closest('#side, .listbtn, #chatmenu, #usermenu')) $('side').classList.remove('open');
}, true);

/* The live log and banners take room from the messages: a reader at the end stays at the end. */
let atEnd = true;
$('log').addEventListener('scroll', () => atEnd = $('log').scrollHeight - $('log').scrollTop - $('log').clientHeight < 80);
new ResizeObserver(() => { if (atEnd && !$('log').querySelector('.empty')) $('log').scrollTop = $('log').scrollHeight; }).observe($('log'));

/* Search inside the open chat. */
document.querySelectorAll('.findbar').forEach(bar => {
  const log = $(bar.dataset.log), input = bar.querySelector('input'), count = bar.querySelector('small');
  let at = 0;
  const run = step => {
    const q = input.value.trim().toLowerCase();
    log.querySelectorAll('.hit, .current').forEach(n => n.classList.remove('hit', 'current'));
    const hits = q ? [...log.querySelectorAll('.msg')].filter(m => m.textContent.toLowerCase().includes(q)) : [];
    hits.forEach(m => m.classList.add('hit'));
    at = hits.length ? (step === null ? hits.length - 1 : (at + step + hits.length) % hits.length) : 0;
    count.textContent = q ? (hits.length ? at + 1 + '/' + hits.length : '0') : '';
    hits[at]?.classList.add('current');
    hits[at]?.scrollIntoView({block: 'center'});
  };
  const close = () => { input.value = ''; run(null); bar.hidden = true; };
  input.oninput = () => run(null);
  input.onkeydown = e => { if (e.key === 'Enter') run(-1); if (e.key === 'Escape') close(); };
  bar.querySelectorAll('button').forEach(b => b.onclick = () => +b.dataset.step ? run(+b.dataset.step) : close());
  document.querySelector(`[data-find="${bar.dataset.log}"]`).onclick = () => {
    if (!bar.hidden) return close();
    bar.hidden = false;
    input.focus();
  };
});
let findTimer;
$('find').oninput = () => { clearTimeout(findTimer); findTimer = setTimeout(drawFind, 300); };
$('send').onclick = send;
$('attach').onclick = () => $('fileinput').click();
$('fileinput').onchange = async e => { await addFiles([...e.target.files]); e.target.value = ''; };
$('text').onpaste = e => {
  const pasted = [...e.clipboardData.files];
  if (pasted.length) { e.preventDefault(); addFiles(pasted); }
};
// Phone keyboards have no Shift+Enter, so there Enter adds a new line and the Send button sends.
const touch = matchMedia('(pointer: coarse)');
if (touch.matches && $('hint')) $('hint').textContent = 'Use the Send button to send';
$('text').oninput = grow;
$('text').onkeydown = e => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !touch.matches) { e.preventDefault(); send(); }
};
$('account').onchange = () => {
  if (chat) call('settings', {chat, pin: $('account').value});
  else draftAccount = $('account').value;
  if (state) syncSettings();
};
$('model').onchange = () => setPrefs({[modelKey()]: $('model').value});
$('effort').onchange = () => setPrefs({[effortKey()]: $('effort').value});
document.querySelectorAll('[data-engine]').forEach(b => b.onclick = () => chooseEngine(b.dataset.engine));
$('boxsetup').onclick = () => boxRequest($('boxsetup'));
$('boxaddkey').onclick = async () => {
  const key = $('boxkey').value.trim();
  if (!key) return note('Paste the key first.', 'error');
  if (await boxRequest($('boxaddkey'), {provider: $('boxprovider').value, key})) $('boxkey').value = '';
};
$('handoff').onchange = () => setPrefs({handoff: $('handoff').value});
$('usernote').oninput = noteState;
$('savenote').onclick = saveNote;
for (const [key] of SAVERS) $(key).onchange = () => setPrefs({[key]: $(key).checked});
for (const [key] of SKILLS) $(key).onchange = () => {
  if (prefs) return setPrefs({[key]: $(key).checked});
  drawSkills();
  note('Still loading, try again.');
};
for (const key of ['fresh', 'cap', 'words']) $(key).onchange = () => setPrefs({[key]: Number($(key).value)});
document.querySelectorAll('[data-preset]').forEach(b => b.onclick = () => usePreset(b.dataset.preset));
$('savertoggle').onclick = () => $('runopts').hidden = !$('runopts').hidden;
$('runopts').querySelector('[data-close]').onclick = () => $('runopts').hidden = true;
$('runopts').onclick = e => { if (e.target === $('runopts')) $('runopts').hidden = true; };
$('savingsbutton').onclick = () => { $('runopts').hidden = true; $('savings').hidden = !$('savings').hidden; };
$('savings').querySelector('[data-close]').onclick = () => $('savings').hidden = true;
$('savings').onclick = e => { if (e.target === $('savings')) $('savings').hidden = true; };
$('chatmore').onclick = () => chat ? openMenu($('chatmore'), $('title').textContent, chatItems(chat)) : note('Send a message first.');
document.querySelectorAll('[data-sheet]').forEach(b => b.onclick = () => {
  for (const id of ['runopts', 'savings']) $(id).hidden = id !== b.dataset.sheet;
});
$('allow').onclick = () => onChat('decide', {allow: true});
$('deny').onclick = () => onChat('decide', {allow: false});
$('stop').onclick = () => onChat('stop');
$('unquote').onclick = () => setQuote('');
$('exportall').onclick = () => location.href = '/api/export?all=1';
$('notify').onclick = () => window.Notification && Notification.requestPermission();
/* A browser that cannot draw text as dots gets a real password box, so a key never shows on screen. */
if (!CSS.supports('-webkit-text-security', 'disc')) new MutationObserver(function hide() {
  document.querySelectorAll('input.secret[type=text]').forEach(i => i.type = 'password');
  return hide;
}()).observe(document.body, {childList: true, subtree: true});
window.onhashchange = route;
route();
// themes.js, the last script, calls start() once every part is loaded.
