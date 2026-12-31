/* Composer and chat extras: slash commands, voice typing, follow-ups, focus mode. */
(() => {
  const box = $('text');
  const put = text => { box.value = text; grow(); box.focus(); };
  const svg = d => { const s = el('span'); s.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`; return s.firstChild; };
  const tool = (cls, label, path, run) => {
    const node = btn('', run, cls);
    node.title = label;
    node.setAttribute('aria-label', label);
    node.append(svg(path));
    return node;
  };

  /* Type / for a ready-made request. */
  const COMMANDS = [
    ['fix', 'Find and fix a bug', 'Find the root cause of this bug first, then fix only that: '],
    ['logs', 'Read the latest errors', 'Show the latest error logs and say what is wrong in a few lines.'],
    ['deploy', 'Check the last deployment', 'Check my last deployment. If it failed, say why and how to fix it.'],
    ['review', 'Review the code', 'Review the latest changes and list real problems only, most serious first: '],
    ['plan', 'Plan before doing', 'Give me a short plan and wait for my approval before changing anything: '],
    ['ui', 'Improve the interface', 'Improve the user interface of this page: '],
    ['status', 'List services', 'List my services and their status in a short table.'],
    ['fa', 'Answer in Persian', 'کوتاه و به فارسی جواب بده: ']];
  const menu = el('div', 'slash');
  menu.hidden = true;
  menu.setAttribute('role', 'listbox');
  document.querySelector('.box').prepend(menu);
  let found = [], at = 0;
  const pick = command => { menu.hidden = true; put(command[2]); };
  const draw = () => {
    menu.hidden = !found.length;
    menu.replaceChildren(...found.map((c, i) => {
      const row = btn('', () => pick(c), i === at ? 'on' : '');
      row.setAttribute('role', 'option');
      row.setAttribute('aria-selected', i === at);
      row.append(el('kbd', '', '/' + c[0]), el('span', '', c[1]));
      return row;
    }));
  };
  box.addEventListener('input', () => {
    const typed = box.value.match(/^\/(\w*)$/);
    found = typed ? COMMANDS.filter(c => c[0].startsWith(typed[1].toLowerCase())) : [];
    at = 0;
    draw();
  });
  // Capture: while the list is open these keys choose from it instead of sending.
  box.addEventListener('keydown', e => {
    if (menu.hidden || e.isComposing) return;
    const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (step) { at = (at + step + found.length) % found.length; draw(); }
    else if (e.key === 'Enter' || e.key === 'Tab') pick(found[at]);
    else if (e.key === 'Escape') menu.hidden = true;
    else return;
    e.preventDefault();
    e.stopImmediatePropagation();
  }, true);
  box.addEventListener('blur', () => setTimeout(() => menu.hidden = true, 200));
  box.placeholder = 'Message Flaude… type / for commands';
  const slash = tool('round', 'Commands', 'M15 4 9 20', () => { put('/'); box.dispatchEvent(new Event('input')); });
  $('attach').after(slash);

  /* Speak instead of typing, where the browser can listen. */
  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (Speech) {
    let listening = null;
    const mic = tool('round mic', 'Voice typing (Persian)', 'M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3M5 11a7 7 0 0 0 14 0M12 18v3', () => {
      if (listening) return listening.stop();
      const before = box.value ? box.value + ' ' : '';
      listening = new Speech();
      listening.lang = 'fa-IR';
      listening.interimResults = listening.continuous = true;
      listening.onresult = e => put(before + [...e.results].map(r => r[0].transcript).join(''));
      listening.onerror = () => note('Voice typing is not available right now.', 'error');
      listening.onend = () => { listening = null; mic.classList.remove('on'); };
      mic.classList.add('on');
      listening.start();
    });
    slash.after(mic);
  }

  /* One tap for the usual next step after an answer. */
  const NEXT = [['Continue', 'ادامه بده.'], ['Shorter', 'همین را خیلی کوتاه‌تر بگو.'], ['Explain simply', 'ساده و مرحله‌به‌مرحله توضیح بده.'], ['Fix it', 'مشکلی که گفتی را درست کن.']];
  const follow = el('div', 'prompts follow', ...NEXT.map(([label, text]) =>
    btn(label, () => { if (box.value.trim()) return note('Send or clear what is in the box first.'); put(text); send(); }, 'chip')));
  follow.hidden = true;
  $('quotebar').before(follow);
  new MutationObserver(() => {
    const last = [...$('log').querySelectorAll('.msg:not(.typingrow)')].at(-1);
    follow.hidden = !last?.classList.contains('agent') || !!$('log').querySelector('.typingrow');
  }).observe($('log'), {childList: true});

  /* Focus mode: only the conversation. Ctrl+. switches it. */
  const focus = () => document.body.classList.toggle('focus');
  $('chatmore').before(tool('ghost icon', 'Focus mode (Ctrl+.)', 'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5', focus));
  document.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.code === 'Period') { e.preventDefault(); focus(); } });
})();

/* Eco: the Max saver preset in one tap, beside the send button. */
(() => {
  const eco = btn('', () => {
    if (!prefs) return note('Still loading, try again.');
    const on = !eco.classList.contains('on');
    usePreset(on ? 'saver' : 'balanced');
    note(on ? 'Token saver is on for all chats. It also skips tests and screenshots.' : 'Token saver is off.', 'success');
  }, 'chipbtn eco');
  eco.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 19C5 9 11 5 20 4c0 10-5 15-13 15M5 20l7-8"/></svg><span>Eco</span>';
  eco.title = 'Use fewer tokens';
  $('savertoggle').after(eco);
  const saver = document.querySelector('[data-preset="saver"]');
  const sync = () => { const on = saver.classList.contains('on'); eco.classList.toggle('on', on); eco.setAttribute('aria-pressed', on); };
  new MutationObserver(sync).observe(saver, {attributes: true, attributeFilter: ['class']});
  sync();
})();
