/* The desk: an outline of the open chat, and two-key jumps between pages. */
(() => {
  /* Outline: every question of this chat; choosing one scrolls to it. */
  const questions = () => [...$('log').querySelectorAll('.msg.user')];
  const list = el('button', 'ghost icon');
  list.type = 'button';
  list.title = 'Questions in this chat';
  list.setAttribute('aria-label', list.title);
  list.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/></svg>';
  $('chatmore').before(list);
  list.onclick = () => {
    if (document.querySelector('dialog')) return;
    const found = questions();
    if (!found.length) return note('This chat has no questions yet.');
    const box = el('dialog', 'ask outline'), close = btn('Close', () => box.close());
    box.setAttribute('aria-label', 'Questions in this chat');
    box.append(el('h2', '', 'Questions in this chat'), el('div', 'palettelist', ...found.map(message => {
      const row = auto('button', '', message.querySelector('.bubble').textContent.trim().slice(0, 120));
      row.type = 'button';
      row.onclick = () => {
        box.close();
        message.scrollIntoView({block: 'start', behavior: document.documentElement.dataset.motion === 'off' ? 'auto' : 'smooth'});
      };
      return row;
    })), close);
    box.onclose = () => box.remove();
    box.onclick = e => { if (e.target === box) box.close(); };
    document.body.append(box);
    box.showModal();
  };

  /* G, then a letter: go to a page without the mouse. */
  const PAGES = {KeyC: 'chat', KeyA: 'accounts', KeyO: 'costs', KeyS: 'skills', KeyP: 'style'};
  let waiting = 0;
  document.addEventListener('keydown', e => {
    if ($('app').hidden || e.ctrlKey || e.metaKey || e.altKey || e.target.closest('input, textarea, select, dialog')) return;
    if (e.code === 'KeyG') return void (waiting = Date.now() + 1200);
    if (Date.now() < waiting && PAGES[e.code]) { e.preventDefault(); location.hash = '#' + PAGES[e.code]; }
    waiting = 0;
  });
})();
