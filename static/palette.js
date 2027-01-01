/* Ctrl+K (or Cmd+K): every page, action and chat in one list. */
const matches = (query, label) => query.toLowerCase().split(/\s+/).every(word => label.toLowerCase().includes(word));
(() => {
  const commands = () => [
    ['New chat', () => $('new').click()],
    ['Accounts', () => location.hash = '#accounts'],
    ['Costs', () => location.hash = '#costs'],
    ['Show or hide the chat list', toggleList],
    ['Usage savings', () => $('savingsbutton').click()],
    ['Settings of this chat', () => { location.hash = '#chat'; $('savertoggle').click(); }],
    ['Skills', () => location.hash = '#skills'],
    ['Appearance', () => location.hash = '#style'],
    ['Keyboard shortcuts', showShortcuts],
    ['Export all chats', () => $('exportall').click()],
    ...[...(state?.chats || [])].reverse().map(c => ['Chat: ' + (c.title || 'New chat'),
      () => { location.hash = '#chat'; openChat(c.id); }])];
  function openPalette() {
    if ($('app').hidden || document.querySelector('dialog')) return;
    const box = el('dialog', 'ask palette'), input = el('input'), list = el('div', 'palettelist');
    input.type = 'search';
    input.dir = 'auto';
    input.placeholder = 'Type a command or a chat name';
    input.setAttribute('aria-label', 'Command');
    const all = commands();
    let found = [], at = 0;
    const run = command => { box.close(); command?.[1](); };
    const draw = () => {
      list.replaceChildren(...found.map((command, i) => {
        const row = auto('button', i === at ? 'on' : '', command[0]);
        row.type = 'button';
        row.onclick = () => run(command);
        return row;
      }));
      list.children[at]?.scrollIntoView({block: 'nearest'});
    };
    input.oninput = () => { found = all.filter(c => matches(input.value.trim(), c[0])).slice(0, 50); at = 0; draw(); };
    input.onkeydown = e => {
      const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
      if (step && found.length) { e.preventDefault(); at = (at + step + found.length) % found.length; draw(); }
      if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); run(found[at]); }
    };
    box.onclose = () => box.remove();
    box.onclick = e => { if (e.target === box) box.close(); };
    box.append(input, list);
    document.body.append(box);
    box.showModal();
    input.oninput();
  }
  const SHORTCUTS = [['Ctrl K', 'Search pages, actions and chats'], ['?', 'Show these shortcuts'], ['Enter', 'Send a message'],
    ['Shift Enter', 'New line'], ['Esc', 'Close a menu or window'], ['Right click', 'Chat actions in the chat list'],
    ['G C', 'Go to the chat'], ['G A', 'Go to accounts'], ['G O', 'Go to costs'], ['G S', 'Go to skills'], ['G P', 'Go to appearance']];
  function showShortcuts() {
    if ($('app').hidden || document.querySelector('dialog')) return;
    const box = el('dialog', 'ask shortcuts'), close = btn('Close', () => box.close());
    box.setAttribute('aria-label', 'Keyboard shortcuts');
    box.append(el('h2', '', 'Keyboard shortcuts'),
      el('dl', '', ...SHORTCUTS.flatMap(([key, text]) => [el('dt', '', el('kbd', '', key)), el('dd', '', text)])), close);
    box.onclose = () => box.remove();
    document.body.append(box);
    box.showModal();
  }
  $('palettebutton').onclick = openPalette;
  document.addEventListener('keydown', e => {
    if (e.key === '?' && !e.ctrlKey && !e.metaKey && !e.target.closest('input, textarea, select')) { e.preventDefault(); showShortcuts(); }
  });
  document.addEventListener('keydown', e => {
    // e.code too: with a Persian keyboard the K key types another letter.
    if ((e.ctrlKey || e.metaKey) && (e.code === 'KeyK' || e.key.toLowerCase() === 'k')) { e.preventDefault(); openPalette(); }
  });
})();
