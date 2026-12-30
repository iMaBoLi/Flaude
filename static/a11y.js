/* Keyboard and screen reader support for sheets, the appearance drawer, the account menu and new answers. */
(() => {
  const DIALOGS = ['savings', 'runopts', 'themes'];
  const inside = box => [...box.querySelectorAll('a[href], button, input, textarea, summary, [tabindex]')]
    .filter(n => !n.disabled && n.checkVisibility());
  const current = () => DIALOGS.map($).find(box => !box.hidden);
  let opener = null, last = null;
  document.addEventListener('focusin', e => { if (!e.target.closest('#savings, #runopts, #themes, .options')) last = e.target; });
  const sync = () => {
    const box = current();
    if (box && !box.contains(document.activeElement)) {
      opener ||= last;
      inside(box)[0]?.focus();
    } else if (!box && opener) {
      opener.focus();
      opener = null;
    }
  };
  for (const id of DIALOGS) new MutationObserver(sync).observe($(id), {attributes: true, attributeFilter: ['hidden'], childList: true});
  $('themes').setAttribute('role', 'dialog');
  $('themes').setAttribute('aria-label', 'Appearance');
  for (const id of ['savings', 'runopts']) $(id).firstElementChild.setAttribute('aria-modal', 'true');

  document.addEventListener('keydown', e => {
    if (document.querySelector('.options, dialog[open]')) return; // they handle their own keys
    const box = current();
    if (box && e.key === 'Escape') box.hidden = true;
    if (box && e.key === 'Tab') {
      const nodes = inside(box), edge = e.shiftKey ? nodes[0] : nodes.at(-1);
      if (document.activeElement === edge || !box.contains(document.activeElement)) {
        e.preventDefault();
        (e.shiftKey ? nodes.at(-1) : nodes[0])?.focus();
      }
    }
    const menu = $('usermenu');
    if (menu.hidden) return;
    if (e.key === 'Escape') return $('userbutton').focus();
    const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (!step) return;
    e.preventDefault();
    const items = [...menu.querySelectorAll('.menuitem')], at = items.indexOf(document.activeElement);
    items[at < 0 ? (step > 0 ? 0 : items.length - 1) : (at + step + items.length) % items.length].focus();
  }, true);

  const live = el('div', 'sr-only');
  live.id = 'announce';
  live.setAttribute('aria-live', 'polite');
  document.body.append(live);
  window.announce = text => { live.textContent = 'Flaude: ' + text.slice(0, 300); };
})();
