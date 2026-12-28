/* The Claude Code page: usage, gateway keys and setup, AI providers, routing, requests and a guide. */
let gwData = null, aiData = null, gwKey = ''; // the key made last in this page
let ccTab = localStorage.ccTab || 'usage', ccDays = 7, ccModel = '';
const opened = new Set();

async function loadGateway() {
  showTab(ccTab);
  const [data, ais] = await Promise.all([call('gateway'), call('ais')]);
  if (!data || !ais) return;
  gwData = data;
  aiData = ais;
  drawGateway();
  loadRailwayUsage();
}
function showTab(tab) {
  ccTab = localStorage.ccTab = tab;
  document.querySelectorAll('[data-cc]').forEach(b => {
    b.classList.toggle('on', b.dataset.cc === tab);
    b.setAttribute('aria-selected', b.dataset.cc === tab);
  });
  document.querySelectorAll('.ccpane').forEach(p => p.hidden = p.dataset.pane !== tab);
}

const copyText = text => navigator.clipboard.writeText(text).then(() => note('Copied.'));
function codeBlock(title, text) {
  return el('div', 'ccterm', el('div', 'ccbar', el('b', 'grow', title), btn('Copy', () => copyText(text), 'ghost')), el('pre', '', text));
}
const compact = n => new Intl.NumberFormat('en', {notation: 'compact', maximumFractionDigits: 1}).format(n);
const empty = text => el('div', 'ccempty', text);
const isPaused = k => k.blocked_until * 1000 > Date.now();

/* ---------------- usage ---------------- */

// a row of the statistics: [requests, errors, input, output, cache, seconds]
const addRows = (a, b) => a.map((v, i) => v + b[i]);
const zero = () => [0, 0, 0, 0, 0, 0];
const dayList = count => [...Array(count)].map((_, i) =>
  new Date(Date.parse(gwData.today) - (count - 1 - i) * 864e5).toISOString().slice(0, 10));
function grouped(days, group) {
  const out = {};
  for (const day of days)
    for (const [name, row] of Object.entries(gwData.stats[day]?.[group] || {})) out[name] = addRows(out[name] || zero(), row);
  return out;
}

function ranks(box, rows) {
  const total = r => r[2] + r[3] + r[4];
  const max = Math.max(1, ...rows.map(([, r]) => total(r)));
  box.replaceChildren(...rows.length ? rows.sort((a, b) => total(b[1]) - total(a[1])).map(([name, r]) => {
    const fill = el('i');
    fill.style.width = Math.max(2, total(r) / max * 100) + '%';
    return el('div', 'ccrank', el('div', 'row', el('b', 'grow ltr', name), el('span', '', compact(total(r)) + ' tokens')),
      el('div', 'meter', fill),
      el('small', 'muted', r[0] + ' requests' + (r[1] ? ' · ' + r[1] + ' failed' : '') + ' · avg ' + (r[5] / r[0]).toFixed(1) + 's'));
  }) : [empty('No usage in this period.')]);
}

function drawUsage() {
  $('ccrange').replaceChildren(...[[1, 'Today'], [7, '7 days'], [30, '30 days']].map(([n, label]) =>
    btn(label, () => { ccDays = n; drawUsage(); }, n === ccDays ? 'on' : '')));
  const days = dayList(ccDays), models = grouped(days, 'models');
  const [requests, errors, input, output, cache, seconds] = Object.values(models).reduce(addRows, zero());
  const stat = (icon, label, value, detail) => el('div', 'tile cctile', el('i', '', icon), el('span', '', label),
    el('b', '', value), el('small', 'muted', detail));
  $('cctotals').replaceChildren(
    stat('⚡', 'Requests', requests.toLocaleString('en'), errors + ' failed'),
    stat('✅', 'Success', requests ? Math.round((requests - errors) / requests * 100) + '%' : '—', 'of all requests'),
    stat('⬆️', 'Input', compact(input), input.toLocaleString('en') + ' tokens'),
    stat('⬇️', 'Output', compact(output), output.toLocaleString('en') + ' tokens'),
    stat('♻️', 'Cache', compact(cache), 'read and written (Anthropic)'),
    stat('⏱️', 'Average time', requests ? (seconds / requests).toFixed(1) + 's' : '—', 'per request'));

  const shown = dayList(Math.max(7, ccDays));
  const totals = shown.map(d => Object.values(gwData.stats[d]?.models || {}).reduce(addRows, zero()));
  const max = Math.max(1, ...totals.map(r => r[2] + r[3] + r[4]));
  $('ccchart').replaceChildren(
    el('div', 'ccchart' + (shown.length > 7 ? ' dense' : ''), ...shown.map((d, i) => {
      const r = totals[i];
      const stack = el('div', 'ccstack', ...[['out', r[3]], ['in', r[2]], ['cache', r[4]]].map(([kind, n]) => {
        const part = el('i', kind);
        part.style.height = n / max * 100 + '%';
        return part;
      }));
      const column = el('div', 'cccol', el('small', '', r[0] ? compact(r[2] + r[3] + r[4]) : ''), stack, el('small', 'muted', d.slice(5)));
      column.title = d + ': ' + r[0] + ' requests, ' + r[2] + ' in, ' + r[3] + ' out, ' + r[4] + ' cache';
      return column;
    })),
    el('div', 'cclegend', el('span', 'in', 'Input'), el('span', 'out', 'Output'), el('span', 'cache', 'Cache')));
  ranks($('ccmodels'), Object.entries(models));
  ranks($('ccbykey'), Object.entries(grouped(days, 'keys')).map(([id, r]) =>
    [gwData.keys.find(k => k.id === id)?.name || 'Deleted key', r]));
}

async function loadRailwayUsage() {
  const data = await call('accounts');
  if (!data) return;
  $('ccrailway').replaceChildren(...data.accounts.length ? data.accounts.map(a => el('div', 'ccacct', auto('b', '', a.full_name || a.name),
    ...a.workspaces.map(usageBlock).filter(Boolean), a.error ? el('small', 'bad', a.error) : null))
    : [empty('No Railway account added.')]);
}

/* ---------------- status ---------------- */

function drawStatus() {
  const usable = aiData.providers.filter(p => p.enabled && p.keys.length);
  const ready = usable.filter(p => p.ready).length;
  const state = !usable.length ? ['bad', 'No AI key yet: add one under Providers']
    : !ready ? ['bad', 'Every provider is paused'] : ['ok', ready + ' of ' + usable.length + ' providers ready'];
  $('ccstatus').replaceChildren(
    btn(state[1], () => showTab('providers'), 'ccpill ' + state[0]),
    btn(gwData.keys.length + ' key(s)', () => showTab('connect'), 'ccpill'),
    btn('🔗 ' + gwData.url, () => copyText(gwData.url), 'ccpill ltr'));
}

/* ---------------- keys and setup ---------------- */

function drawKeys() {
  const used = grouped(dayList(30), 'keys');
  $('gwkeys').replaceChildren(...gwData.keys.map(k => el('div', 'keyrow',
    el('span', 'grow', el('b', '', k.name), el('code', 'fullkey', k.key || 'wr-••••' + k.tail),
      k.key ? null : el('small', 'muted', 'Made before keys were saved: it still works, but cannot be shown.'),
      el('small', 'muted ltr', 'created ' + moment(k.created) + ' · last used ' + moment(k.used)
        + (used[k.id] ? ' · ' + used[k.id][0] + ' requests in 30 days' : ''))),
    k.key ? btn('Copy', () => copyText(k.key), 'ghost') : null,
    btn('❌', async () => { if (sure('Delete this key? Claude Code using it stops working.') && await call('gateway', {revoke: k.id})) loadGateway(); }, 'danger'))));
}

function drawSetup() {
  const key = gwKey || gwData.keys.filter(k => k.key).at(-1)?.key || 'YOUR_KEY';
  const env = {ANTHROPIC_BASE_URL: gwData.url, ANTHROPIC_AUTH_TOKEN: key, ...ccModel ? {ANTHROPIC_MODEL: ccModel} : {}};
  const shell = (line, after) => Object.entries(env).map(line).join('\n') + '\n' + after;
  const model = el('select');
  model.append(new Option('Use the Routing tab', ''), ...gwData.providers.map(p =>
    new Option(p.name + (p.model ? ' · ' + p.model : ''), p.model ? p.id + '/' + p.model : p.id)));
  model.value = ccModel;
  model.onchange = () => { ccModel = model.value; drawSetup(); };
  $('gwsetup').replaceChildren(
    key === 'YOUR_KEY' ? el('div', 'alert', 'Replace YOUR_KEY with a key from step 1.') : '',
    el('label', 'modelline', 'Model in these snippets', model),
    codeBlock('Install · macOS / Linux', 'curl -fsSL https://claude.ai/install.sh | bash'),
    codeBlock('Install · Windows PowerShell', 'irm https://claude.ai/install.ps1 | iex'),
    codeBlock('Run · macOS / Linux', shell(([k, v]) => `export ${k}="${v}"`, 'claude')),
    codeBlock('Run · Windows PowerShell', shell(([k, v]) => `$env:${k}="${v}"`, 'claude')),
    codeBlock('Keep it · ~/.claude/settings.json', JSON.stringify({env}, null, 2)),
    codeBlock('Check the connection', `curl ${gwData.url}/v1/models -H "x-api-key: ${key}"`));
}

/* ---------------- routing ---------------- */

function drawRoutes() {
  const s = gwData.settings;
  const row = (name, title, detail, first) => {
    const select = el('select'), model = el('input'), list = el('datalist');
    select.append(...[...first, ...gwData.providers.map(p => [p.id, p.name])].map(([id, label]) => new Option(label, id)));
    if (![...select.options].some(o => o.value === s[name].pid)) select.append(new Option(s[name].pid + ' (not available)', s[name].pid));
    select.value = s[name].pid;
    model.value = s[name].model;
    model.dir = 'ltr';
    model.placeholder = gwData.providers.find(p => p.id === s[name].pid)?.model || 'model: automatic';
    model.disabled = ['', 'auto'].includes(s[name].pid);
    list.id = 'gw-' + name;
    model.setAttribute('list', list.id);
    const save = async value => { if (await call('gateway', {settings: {[name]: value}})) loadGateway(); };
    select.onchange = () => save({pid: select.value, model: ''});
    model.onchange = () => save({pid: select.value, model: model.value});
    model.onfocus = async () => {
      model.onfocus = null;
      const data = await call('ai-models?' + query({id: s[name].pid}));
      if (data) list.replaceChildren(...data.models.map(m => new Option(m)));
    };
    return el('div', 'ccroute', el('b', '', title), el('small', 'muted', detail), el('div', 'row', select, model, list,
      btn('▶ Test', async () => {
        note('Testing…');
        const data = await call('gateway', {test: name});
        if (data) { note(data.note); loadGateway(); }
      })));
  };
  const fallback = el('input', 'switch');
  fallback.type = 'checkbox';
  fallback.checked = s.fallback;
  fallback.onchange = () => call('gateway', {settings: {fallback: fallback.checked}});
  $('gwroutes').replaceChildren(
    row('main', 'Main model', 'Answers your prompts.', [['auto', '✨ Auto (moves on when a key is blocked)']]),
    row('small', 'Small background tasks', 'Requests for a haiku model: titles, summaries.', [['', 'Same as main'], ['auto', '✨ Auto']]),
    el('label', 'check', fallback, 'If the chosen AI fails, use any other'));
}

/* ---------------- providers ---------------- */

async function changeAI(id, fields) { if (await call('ai', {id, ...fields})) loadGateway(); }

function drawProviders() {
  if (!aiData) return;
  const find = $('ccfind').value.trim().toLowerCase();
  const rows = aiData.providers.filter(p => p.name.toLowerCase().includes(find))
    .sort((a, b) => !!b.keys.length - !!a.keys.length); // connected first
  $('aicards').replaceChildren(...rows.length ? rows.map(providerCard) : [empty('Nothing found.')]);
}

function providerCard(p) {
  const state = !p.enabled ? 'off' : !p.keys.length ? 'no key' : p.ready ? 'ready' : 'paused';
  const toggle = el('input', 'switch');
  toggle.type = 'checkbox';
  toggle.checked = p.enabled;
  toggle.onchange = () => changeAI(p.id, {enabled: toggle.checked});
  const model = el('input'), list = el('datalist');
  list.id = 'm-' + p.id;
  model.setAttribute('list', list.id);
  model.value = p.model; model.dir = 'ltr'; model.placeholder = 'automatic';
  model.onfocus = async () => {
    model.onfocus = null;
    if (!p.keys.length) return;
    const data = await call('ai-models?' + query({id: p.id}));
    if (data) list.replaceChildren(...data.models.map(m => new Option(m)));
  };
  model.onchange = () => changeAI(p.id, {model: model.value});
  const label = el('input'), add = el('input');
  label.placeholder = 'Key name (optional)';
  // Plain text drawn as dots: the browser must not treat a key as a password and offer to save it.
  add.type = 'text'; add.className = 'secret'; add.placeholder = 'API key'; add.autocomplete = label.autocomplete = 'off';
  add.spellcheck = false; add.autocapitalize = 'none';
  const link = el('a', '', '🔗 Get a key');
  link.href = p.url; link.target = '_blank'; link.rel = 'noopener';
  const paused = p.keys.some(isPaused);
  const left = Object.entries(p.remaining).map(([k, v]) => k + ': ' + v).join(', ');
  const row = el('details', 'prov ' + state.replace(' ', ''),
    el('summary', '', el('span', 'avatar', p.name[0]),
      el('span', 'grow', el('b', '', p.name), el('small', 'muted', p.keys.length + ' key(s)')),
      el('span', 'use muted', p.requests + ' today'),
      el('span', 'badge ' + (state === 'ready' ? 'ok' : state === 'paused' ? 'bad' : ''), state)),
    el('div', 'provbody',
      p.custom ? null : el('div', 'row', el('span', 'grow'), link),
      el('div', 'summary', tile('Requests today', p.requests), tile('Tokens today', p.tokens.toLocaleString('en'))),
      left ? stat('Left (reported by provider)', left) : null,
      p.keys.length ? el('div', 'keys', ...p.keys.map(k => el('div', 'keyrow',
        el('span', 'dot', isPaused(k) ? '🔴' : '🟢'),
        el('span', 'grow', el('b', '', k.label || 'Key'), el('small', 'muted ltr', '••••' + k.tail + ' · ' + k.requests + ' requests · ' + k.tokens + ' tokens'),
          isPaused(k) ? el('small', 'bad', 'paused: ' + k.error.slice(0, 120)) : null),
        btn('❌', () => sure('Remove this key?') && changeAI(p.id, {remove: k.id}), 'danger')))) : null,
      el('div', 'addkey', label, add,
        btn('+ Add key', () => add.value.trim() && changeAI(p.id, {add: add.value, label: label.value}), 'primary')),
      el('label', 'modelline', 'Default model', model, list),
      el('div', 'row', el('label', 'check grow', toggle, 'Enabled'),
        paused ? btn('Try again now', () => changeAI(p.id, {unblock: true})) : null,
        p.custom ? btn('Delete this provider', () => sure('Delete ' + p.name + '?') && changeAI(p.id, {delete: true}), 'danger') : null)));
  row.open = opened.has(p.id);
  row.ontoggle = () => row.open ? opened.add(p.id) : opened.delete(p.id);
  return row;
}

/* ---------------- requests ---------------- */

function drawLog() {
  $('gwlog').replaceChildren(...gwData.log.length ? gwData.log.map(r => el('div', 'keyrow',
    el('span', 'ccdot ' + (r.error ? 'bad' : 'ok')),
    el('span', 'grow', el('b', 'ltr', (r.provider ? r.provider + ' · ' : '') + r.model),
      el('small', 'muted ltr', moment(r.ts) + ' · asked for ' + r.asked),
      r.error ? el('small', 'bad ltr', r.error) : null),
    el('span', 'ccnums', el('b', '', compact(r.input) + ' ↑ ' + compact(r.output) + ' ↓'),
      el('small', 'muted', [r.cache ? compact(r.cache) + ' cache' : '', r.seconds !== undefined ? r.seconds + 's' : ''].filter(Boolean).join(' · ')))))
    : [empty('No request yet.')]);
}

/* ---------------- guide ---------------- */

const GUIDE = [
  ['⌨️ In the terminal', [['claude', 'Start in the current folder'], ['claude -c', 'Continue the last conversation'],
    ['claude -r', 'Pick an earlier conversation'], ['claude -p "…"', 'One answer, then exit (for scripts)'],
    ['claude --model provider/model', 'One AI for this session'], ['claude doctor', 'Check the installation'],
    ['claude update', 'Update Claude Code']]],
  ['💬 Slash commands', [['/init', 'Write a CLAUDE.md for the project'], ['/clear', 'Start over with empty context'],
    ['/compact', 'Summarize to free context'], ['/model', 'Change the model'], ['/memory', 'Edit the memory files'],
    ['/permissions', 'What may run without asking'], ['/mcp', 'Connected tool servers'], ['/agents', 'Subagents'],
    ['/resume', 'Open an earlier conversation'], ['/status', 'Version, model and connection'], ['/help', 'Every command']]],
  ['🎹 Keys', [['Esc', 'Stop the answer'], ['Esc Esc', 'Go back to an earlier message'], ['Shift+Tab', 'Switch permission mode (plan, auto accept)'],
    ['@path', 'Attach a file'], ['!command', 'Run a shell command'], ['Ctrl+C', 'Cancel; twice to exit']]],
  ['🧩 Project files', [['CLAUDE.md', 'Project rules, read at every start'], ['~/.claude/CLAUDE.md', 'Your rules for every project'],
    ['.claude/settings.json', 'Permissions and hooks of the project'], ['.claude/commands/', 'Your own slash commands'],
    ['claude mcp add --transport http name url', 'Add a tool server']]],
  ['🩺 When it fails', [['401', 'The gateway key is wrong or deleted: check Connect'], ['429', 'Every provider key is paused: see Providers'],
    ['400 prompt is too long', 'Run /compact or /clear'], ['No provider can be used', 'Add a key under Providers'],
    ['Weak answers or broken tools', 'Choose a stronger model under Routing']]],
  ['⚠️ Good to know', [['Thinking, web search', 'Work only with an Anthropic key'], ['Token cost', 'Paid to the provider of the key'],
    ['API_TIMEOUT_MS', 'Raise it in env for slow models']]]];
$('ccguide').replaceChildren(...GUIDE.map(([title, rows]) => el('div', 'card', el('h2', '', title),
  ...rows.map(([code, text]) => el('div', 'cccmd', el('code', '', code), el('span', 'muted', text))))));

function drawGateway() {
  drawStatus();
  drawUsage();
  drawKeys();
  drawSetup();
  drawRoutes();
  drawProviders();
  drawLog();
}

$('gwcreate').onsubmit = async e => {
  e.preventDefault();
  const data = await call('gateway', {create: $('gwname').value});
  if (!data) return;
  gwKey = data.key;
  e.target.reset();
  note(data.note);
  loadGateway();
};
$('gwrefresh').onclick = loadGateway;
$('ccfind').oninput = drawProviders;
document.querySelectorAll('[data-cc]').forEach(b => b.onclick = () => showTab(b.dataset.cc));
