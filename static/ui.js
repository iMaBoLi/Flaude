/* Themed dropdowns: each <select> keeps its value and events, with a list drawn in the site's style. */
(() => {
  let open = null;
  const close = () => { open?.list.remove(); open?.button.setAttribute('aria-expanded', 'false'); open = null; };
  function enhance(select) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'select';
    button.setAttribute('aria-haspopup', 'listbox');
    const draw = () => {
      button.textContent = select.selectedOptions[0]?.textContent || '';
      button.disabled = select.disabled;
    };
    const proto = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
    Object.defineProperty(select, 'value', {get: () => proto.get.call(select),
      set: v => { proto.set.call(select, v); draw(); }});
    new MutationObserver(draw).observe(select, {childList: true, attributes: true, subtree: true});
    button.onclick = e => {
      e.preventDefault();
      if (open?.button === button) return close();
      close();
      const list = document.createElement('div');
      list.className = 'options';
      list.setAttribute('role', 'listbox');
      list.append(...[...select.options].map(option => {
        const item = document.createElement('button');
        item.type = 'button';
        const [title, ...rest] = option.textContent.split(' · ');
        const main = document.createElement('b');
        main.textContent = title;
        item.append(main);
        if (rest.length) {
          const hint = document.createElement('small');
          hint.textContent = rest.join(' · ');
          item.append(hint);
        }
        item.setAttribute('role', 'option');
        item.setAttribute('aria-selected', option.selected);
        item.onclick = () => {
          select.value = option.value;
          select.dispatchEvent(new Event('change'));
          close();
          button.focus();
        };
        return item;
      }));
      list.onkeydown = e => {
        const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
        if (!step) return;
        e.preventDefault();
        const items = [...list.children];
        items[(items.indexOf(document.activeElement) + step + items.length) % items.length].focus();
      };
      document.body.append(list);
      const at = button.getBoundingClientRect(), below = innerHeight - at.bottom - 12;
      const up = below < 220 && at.top > below;
      list.style.left = at.left + 'px';
      list.style.width = at.width + 'px';
      list.style.maxHeight = Math.min(300, up ? at.top - 12 : below) + 'px';
      list.style[up ? 'bottom' : 'top'] = (up ? innerHeight - at.top : at.bottom) + 6 + 'px';
      button.setAttribute('aria-expanded', 'true');
      open = {button, list};
      (list.querySelector('[aria-selected=true]') || list.firstChild)?.focus();
    };
    select.hidden = true;
    select.after(button);
    draw();
  }
  document.querySelectorAll('select').forEach(enhance);
  document.addEventListener('click', e => { if (open && !e.target.closest('.options, .select')) close(); }, true);
  document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
  document.addEventListener('scroll', e => { if (open && !open.list.contains(e.target)) close(); }, true);
  window.addEventListener('resize', close);
})();

/* Themed confirm and prompt. Resolves to true/false, or the text/null when a value is given. */
function dialog(title, value) {
  return new Promise(resolve => {
    const box = document.createElement('dialog');
    box.className = 'ask';
    box.innerHTML = '<form method="dialog"><b></b><input dir="auto"><div class="row"><button value="">Cancel</button><button value="ok" class="primary">OK</button></div></form>';
    const form = box.firstChild, input = form.querySelector('input'), ok = form.querySelector('.primary');
    form.querySelector('b').textContent = title;
    const asking = value !== undefined;
    input.hidden = !asking;
    input.value = value || '';
    // Enter in the box must accept, not press Cancel, the first button.
    input.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); ok.click(); } };
    box.onclose = () => {
      const yes = box.returnValue === 'ok';
      box.remove();
      resolve(asking ? (yes ? input.value : null) : yes);
    };
    document.body.append(box);
    box.showModal();
    if (asking) input.select();
  });
}
