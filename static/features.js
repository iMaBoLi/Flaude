/* Flaude helpers: command palette, quick prompts, jump to latest, drafts. Pins live in app.js. */
(() => {
  const make = (tag, cls, ...c) => el(tag, cls, ...c);

  /* Command palette: Ctrl/Cmd + K */
  const palette = make('div', 'overlay top');
  palette.hidden = true;
  const input = make('input');
  input.placeholder = 'Search chats and commands…';
  input.dir = 'auto';
  const list = make('div', 'results');
  palette.append(make('div', 'sheet palette', input, list));
  document.body.append(palette);
  let rows = [], at = 0;
  const commands = () => [
    ['＋ New chat', () => $('new').click()],
    ['👤 Railway accounts', () => location.hash = '#accounts'],
    ['⚡ Usage savings', () => $('savingsbutton').click()],
    ['🎛️ Chat settings', () => $('savertoggle').click()],
    ['🎨 Appearance', () => $('theme').click()],
    ['🔎 Search in this chat', () => document.querySelector('[data-find="log"]').click()],
    ['📦 Export all chats', () => $('exportall').click()],
    ...(state?.chats || []).slice().reverse().map(c => ['💬 ' + (c.title || 'New chat'), () => { location.hash = '#chat'; openChat(c.id); }])];
  const mark = () => [...list.children].forEach((n, i) => n.classList.toggle('on', i === at));
  const hide = () => palette.hidden = true;
  function draw() {
    const q = input.value.trim().toLowerCase();
    rows = commands().filter(([label]) => label.toLowerCase().includes(q)).slice(0, 40);
    at = 0;
    list.replaceChildren(...rows.map(([label, run]) => auto('button', '', label)));
    [...list.children].forEach((n, i) => { n.type = 'button'; n.onclick = () => { hide(); rows[i][1](); }; });
    mark();
  }
  function show() {
    if ($('app').hidden) return;
    palette.hidden = false;
    input.value = '';
    draw();
    input.focus();
  }
  input.oninput = draw;
  input.onkeydown = e => {
    const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (step && rows.length) {
      e.preventDefault();
      at = (at + step + rows.length) % rows.length;
      mark();
      list.children[at].scrollIntoView({block: 'nearest'});
    } else if (e.key === 'Enter') { e.preventDefault(); list.children[at]?.click(); }
  };
  palette.onclick = e => { if (e.target === palette) hide(); };
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.code === 'KeyK') { e.preventDefault(); palette.hidden ? show() : hide(); }
    if (e.key === 'Escape') hide();
  });
  const opener = btn('', show, 'chipbtn');
  opener.title = 'Quick commands (Ctrl+K)';
  opener.innerHTML = '<span class="accicon">⌘</span><span class="acctext">Ctrl K</span>';
  $('quick').prepend(opener);

  /* Quick prompts above the box; your own are saved with your account. */
  const DEFAULT_PROMPTS = ['Why did my last deployment fail?', 'Show the latest error logs', 'List my services and their status', 'How much am I spending?'];
  const own = () => JSON.parse(localStorage.prompts || '[]');
  const bar = make('div', 'prompts');
  const save = rows => { localStorage.prompts = JSON.stringify(rows); savePrefs(); drawPrompts(); };
  const use = text => { $('text').value = text; grow(); $('text').focus(); };
  function drawPrompts() {
    bar.replaceChildren(
      btn('＋ Save prompt', () => {
        const text = $('text').value.trim();
        if (!text) return note('Write the prompt in the box first.');
        if (text.length > 300 || own().length >= 5) return note('Up to 5 prompts of 300 characters.');
        save([...own(), text]);
      }, 'chip add'),
      ...own().map(text => {
        const chip = auto('span', 'chip mine', btn(text, () => use(text)), btn('✕', () => save(own().filter(t => t !== text))));
        return chip;
      }),
      ...DEFAULT_PROMPTS.map(text => btn(text, () => use(text), 'chip')));
  }
  document.querySelector('.box').before(bar);
  window.drawPrompts = drawPrompts;
  drawPrompts();

  /* Jump to the latest message. */
  const down = btn('↓', () => $('log').scrollTo({top: $('log').scrollHeight, behavior: 'smooth'}), 'jump');
  down.title = 'Latest message';
  down.hidden = true;
  document.querySelector('.composer').prepend(down);
  $('log').addEventListener('scroll', () => down.hidden = $('log').scrollHeight - $('log').scrollTop - $('log').clientHeight < 200);

  /* An unsent message stays with its chat. */
  const key = () => 'draft:' + (localStorage.owner || '') + ':' + (chat || 'new');
  $('text').addEventListener('input', () => $('text').value ? sessionStorage[key()] = $('text').value : sessionStorage.removeItem(key()));
  let last;
  setInterval(() => {
    if (last === key()) return;
    if (last !== undefined) { $('text').value = sessionStorage[key()] || ''; grow(); }
    last = key();
  }, 300);
  $('send').addEventListener('click', () => sessionStorage.removeItem(key()));
})();
