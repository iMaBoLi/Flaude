/* Flaude helpers: quick prompts, jump to latest. Pins live in app.js. */
(() => {
  const make = (tag, cls, ...c) => el(tag, cls, ...c);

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
})();
