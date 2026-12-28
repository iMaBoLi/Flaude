/* Flaude motion. Everything here is decoration, and all of it stops when animations are off. */
(() => {
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const moving = () => !calm.matches && document.documentElement.dataset.motion !== 'off';
  const play = (node, frames, options) => moving() && node.animate(frames, {fill: 'backwards', easing: 'cubic-bezier(.2,.9,.25,1)', ...options});
  const from = (x, y, scale = 1) => [{opacity: 0, transform: `translate(${x}px,${y}px) scale(${scale})`}, {opacity: 1, transform: 'none'}];

  /* Lists are redrawn on every poll, so only what was not there before moves. */
  function entering(box, selector, key, frames, gap) {
    let seen = new Set();
    new MutationObserver(() => {
      if (!box.getClientRects().length) return void (seen = new Set()); // hidden: play again next time
      const rows = [...box.querySelectorAll(selector)];
      let n = 0;
      rows.forEach(row => { if (!seen.has(key(row))) play(row, frames, {duration: 480, delay: Math.min(n++, 10) * gap}); });
      if (rows.length) seen = new Set(rows.map(key));
    }).observe(box, {childList: true});
  }
  entering($('chats'), '.chatrow', row => row.querySelector('.chatname').title, from(-28, 0), 45);
  entering($('accounts'), '.account', row => row.querySelector('.ltr').textContent, from(0, 36, .96), 90);

  /* Numbers count up and usage bars fill when they first appear. */
  let counted = '';
  new MutationObserver(() => {
    const values = [...$('totals').querySelectorAll('b')];
    const signature = values.map(v => v.textContent).join('|');
    if (!values.length || signature === counted || !moving()) return;
    counted = signature;
    values.forEach(node => {
      const text = node.textContent, match = text.match(/^(\$?)(\d+(?:\.\d+)?)(.*)$/);
      if (!match) return;
      const [, sign, number, rest] = match, digits = (number.split('.')[1] || '').length, start = performance.now();
      const step = now => {
        const t = Math.min(1, (now - start) / 900);
        node.textContent = t < 1 ? sign + (number * (1 - (1 - t) ** 3)).toFixed(digits) + rest : text;
        if (t < 1 && node.isConnected) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    });
    document.querySelectorAll('.meter i').forEach((bar, i) =>
      play(bar, [{width: '0%'}, {width: bar.style.width}], {duration: 1100, delay: 150 + i * 80}));
  }).observe($('totals'), {childList: true});

  /* Each page sweeps in when it is opened. */
  const pages = () => {
    const page = document.querySelector('.page:not([hidden])');
    if (page) [...page.children].forEach((part, i) => play(part, from(0, 22), {duration: 450, delay: i * 70}));
  };
  window.addEventListener('hashchange', pages);

  /* The first screen builds itself piece by piece. */
  new MutationObserver(() => {
    const empty = $('log').querySelector('.empty');
    if (!empty || empty.dataset.played) return;
    empty.dataset.played = '1';
    [...empty.querySelectorAll('.emptylogo, h2, p, .starter, .cta')].forEach((n, i) =>
      play(n, n.classList.contains('emptylogo') ? [{transform: 'rotate(-200deg) scale(0)'}, {transform: 'none'}] : from(0, 28),
        {duration: 650, delay: i * 80}));
  }).observe($('log'), {childList: true});

  /* Sheets rise with their rows one after another. */
  for (const id of ['savings', 'runopts']) new MutationObserver(() => {
    if ($(id).hidden) return;
    play($(id).firstElementChild, from(0, 60, .94), {duration: 420});
    $(id).querySelectorAll('.presets button, .toggle, .field').forEach((n, i) =>
      play(n, from(0, 16), {duration: 360, delay: 80 + Math.min(i, 12) * 30}));
  }).observe($(id), {attributes: true, attributeFilter: ['hidden']});

  /* A ripple from where a button is pressed. */
  document.addEventListener('pointerdown', e => {
    const button = e.target.closest('button, .starter, .cta, .railbtn');
    if (!button || button.disabled || !moving()) return;
    const box = button.getBoundingClientRect(), size = Math.max(box.width, box.height) * 2;
    const ink = document.createElement('span');
    ink.className = 'ripple';
    Object.assign(ink.style, {width: size + 'px', height: size + 'px',
      left: e.clientX - size / 2 + 'px', top: e.clientY - size / 2 + 'px',
      clipPath: `inset(${box.top - e.clientY + size / 2}px ${e.clientX + size / 2 - box.right}px ${e.clientY + size / 2 - box.bottom}px ${box.left - e.clientX + size / 2}px)`});
    (button.closest('dialog') || document.body).append(ink);
    ink.animate([{transform: 'scale(0)', opacity: .35}, {transform: 'scale(1)', opacity: 0}], {duration: 550, easing: 'ease-out'})
      .onfinish = () => ink.remove();
  });

  /* A soft light follows the pointer, and cards lean toward it. */
  const glow = document.createElement('div');
  glow.className = 'glow';
  glow.setAttribute('aria-hidden', 'true');
  document.body.append(glow);
  let frame;
  document.addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse' || frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      glow.style.transform = `translate(${e.clientX}px,${e.clientY}px)`;
      const card = e.target.closest?.('.starter, .tile');
      if (!card || !moving()) return;
      const box = card.getBoundingClientRect();
      card.style.rotate = `${-(e.clientY - box.top) / box.height + .5} ${(e.clientX - box.left) / box.width - .5} 0 7deg`;
      card.addEventListener('pointerleave', () => card.style.rotate = '', {once: true});
    });
  });

  /* The sign-in screen assembles. */
  new MutationObserver(() => {
    if (!$('signin').hidden) document.querySelectorAll('.signart > *, .signbox > :not([hidden])').forEach((n, i) =>
      play(n, from(0, 34), {duration: 700, delay: i * 70}));
  }).observe($('signin'), {attributes: true, attributeFilter: ['hidden']});
})();
