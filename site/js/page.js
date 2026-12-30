import { HEADINGS, Walk } from './ant.js';
import { connect } from './climb.js';
import { Folding } from './folding.js';
import { bindLocaleSwitcher, i18n } from './i18n.js';
import { Viewer, frame, still } from './viewer.js';

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const num = (n) => i18n.num(n);
const t = (key, params) => i18n.t(key, params);
const boards = new Map(JSON.parse($('#boards').textContent).map((b) => [b.id, b]));
const record = Math.min(...[...boards.values()].map((b) => b.black.length));
bindLocaleSwitcher();

// --- background checks -------------------------------------------------------

const worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' });
const waiting = new Map();
let ticket = 0;
worker.onmessage = ({ data }) => { waiting.get(data.id)?.(data.answer); waiting.delete(data.id); };
const ask = (task, board, cert) => new Promise((done) => {
  waiting.set(++ticket, done);
  worker.postMessage({ id: ticket, task, cert, board: { black: board.black, ant: board.ant, heading: board.heading } });
});
const certs = new Map();
const certificate = async (id) => {
  if (!certs.has(id)) certs.set(id, fetch(i18n.asset(`data/certificates/${id}.json`)).then((r) => r.json()));
  return certs.get(id);
};
const ms = (elapsed) => i18n.ms(elapsed);

// --- rooms ---------------------------------------------------------------------

const root = document.documentElement;
let room = root.dataset.room;

/** Show one part of the page. The bar at the top tells which. */
function enter(name) {
  if (name !== 'home') viewer.pause();
  room = root.dataset.room = name;
  for (const a of $$('[data-door]')) {
    if (a.dataset.door === name) {
      a.setAttribute('aria-current', 'page');
      a.parentElement.scrollLeft = a.offsetLeft - a.parentElement.offsetLeft - 60;
    } else a.removeAttribute('aria-current');
  }
}

/** Go to a place on the page, whatever room it is in and whatever it is folded into. */
function visit(id) {
  const place = document.getElementById(id);
  if (!place) return false;
  const part = place.closest('[data-room]:not(html)');
  enter(part?.dataset.room ?? 'home');
  if (place.closest('.results tr')?.matches(':not([data-top])')) show('');
  for (let d = place.matches('section') ? place.querySelector(':scope > .fold') : place.closest('details'); d; d = d.parentElement.closest('details')) d.open = true;
  if (part && place !== part.parentElement.querySelector(`[data-room="${room}"]`)) place.scrollIntoView({ block: 'start', behavior: 'instant' });
  else scrollTo({ top: 0, behavior: 'instant' });
  return true;
}

// --- the viewer ----------------------------------------------------------------

const panel = $('.viewer');
const scrub = $('#scrub');
const playButton = $('#play');
const verdict = $('#verdict');

let shows = null;   // what the button says now
const viewer = new Viewer($('#board'), (v) => {
  const { walk } = v;
  $('#step').textContent = num(walk.time);
  $('#black').textContent = num(walk.black);
  $('#pose').textContent = t('pose', { x: walk.x, y: walk.y, heading: i18n.heading(walk.heading) }).replace(/-/g, '−');
  if (document.activeElement !== scrub || v.playing) scrub.value = Math.round(v.progress * 1000);
  scrub.setAttribute('aria-valuetext', t('scrub_value', { step: num(walk.time) }));
  if (shows !== v.playing) {
    shows = v.playing;
    playButton.setAttribute('aria-pressed', shows);
    playButton.lastElementChild.textContent = shows ? t('pause') : t('play');
  }
  for (const c of $$('#chapters button')) c.setAttribute('aria-current', Number(c.dataset.step) === walk.time);
});

let current = null;

/** Show a start: b from the list above, or one from the table of all numbers. */
function open(b, { play = false, push = false } = {}) {
  current = b;
  edit(false);
  for (const a of $$('.sign a')) {
    if (a.dataset.board === (b.beside ?? b.id)) a.setAttribute('aria-current', 'true');
    else a.removeAttribute('aria-current');
  }
  for (const a of $$('.board')) {
    a.hidden = a.id !== `b${b.id}`;
    a.removeAttribute('data-more');
  }
  for (const a of $$('.thumbs [aria-pressed="true"]')) a.setAttribute('aria-pressed', 'false');
  $('#chapters').replaceChildren(...b.chapters.map(({ step, label, image, picture }) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.step = step;
    const text = document.createElement('span');
    text.textContent = label;
    button.append(picture ?? Object.assign(new Image(180, 135), { src: image, alt: '', decoding: 'async' }), text);
    button.onclick = () => { viewer.pause(); viewer.fit(); viewer.toStep(step); };
    return button;
  }));
  viewer.pause();
  viewer.load(b, b.end);
  caption(b);
  if (push) {
    history[room === 'home' ? 'replaceState' : 'pushState'](null, '', `#${b.id === 'number' ? b.count : b.id}`);
    enter('home');
  }
  if (play) viewer.play();
}

/** Show a start that has no entry of its own above: its credit, and what is known about it. */
function extra({ black, ant = [0, 0], heading = 0 }, end, credit, words) {
  open({ id: 'extra', black, ant, heading, end, credit, chapters: [] });
  verdict.hidden = false;
  verdict.textContent = words;
  toBoard();
  if (!calm()) viewer.play();
}

function select(id, options) {
  if (boards.has(id)) open(boards.get(id), options);
}

// One start for each number of squares. Those without a file of their own above are fetched when needed.

const slots = new Map($$('.slots a').map((a) => [Number(a.dataset.n), a]));
const files = new Map();
let asked = 0;

async function go(n, options) {
  const slot = slots.get(n);
  if (!slot) return;
  const mine = ++asked;
  if (slot.dataset.board) { select(slot.dataset.board, options); return; }
  if (!files.has(n)) {
    files.set(n, fetch(`data/firsts/${n}.json`).then((r) => {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }));
  }
  let d;
  try {
    d = await files.get(n);
  } catch {
    files.delete(n);
    if (mine === asked) $('#shown').textContent = t('load_error', { n });
    return;
  }
  if (mine !== asked) return;
  const box = frame(d), walk = new Walk(d);
  const chapters = d.chapters.map((c) => ({ ...c, picture: still(walk.to(c.step), box, 360, 270) }));
  certs.set('number', Promise.resolve(d.certificate));
  describe(d);
  open({ ...d, id: 'number', chapters }, options);
}

/** Who and how many, over the board, with the way to the neighbours. */
function caption(b) {
  const n = b.black.length, bold = document.createElement('b');
  bold.textContent = t('squares_count', { count: n, n: num(n) });
  $('#shown').replaceChildren(bold, ` ${b.credit}`);
  $('.shown .pair').hidden = b.id === 'extra';
  for (const [button, m, text] of [[$('#less'), n - 1, `‹ ${n - 1}`], [$('#more'), n + 1, `${n + 1} ›`]]) {
    button.textContent = text;
    button.disabled = !slots.has(m);
    button.title = slots.has(m) ? t('show_start', { m }) : t('no_start_known');
    button.onclick = () => go(m, { play: viewer.playing || !calm(), push: true });
  }
  for (const [m, a] of slots) {
    if (m === n && (a.dataset.board ?? 'number') === b.id) a.setAttribute('aria-current', 'true');
    else a.removeAttribute('aria-current');
  }
}

/** Fill in the details of a start from the table. */
function describe(d) {
  const field = (name) => $(`#bnumber [data-field="${name}"]`);
  const minus = (s) => String(s).replace(/-/g, '−');
  for (const name of ['title', 'date', 'story', 'drop']) field(name).textContent = d[name];
  field('links').replaceChildren(...d.links.map(({ url, label }) => {
    const item = document.createElement('li');
    item.append(Object.assign(document.createElement('a'), { href: url, textContent: label }));
    return item;
  }));
  const f = d.facts;
  field('facts').replaceChildren(...[
    [i18n.fact('box'), `${f.box[0]} × ${f.box[1]}`],
    [i18n.fact('ant'), minus(i18n.fact('ant_val', { pos: `(${d.ant.join(', ')})`, heading: i18n.heading(d.heading) }))],
    [i18n.fact('settles'), num(f.settles)],
    [i18n.fact('gain'), f.gain],
    [i18n.fact('lap_growth'), f.lap_growth],
  ].map(([name, value]) => {
    const row = document.createElement('div');
    row.append(Object.assign(document.createElement('dt'), { textContent: name }), Object.assign(document.createElement('dd'), { textContent: value }));
    return row;
  }));
  field('coords').textContent = minus(d.black.map((c) => `(${c.join(', ')})`).join(', '));
  field('file').href = `data/firsts/${d.count}.json`;
  $('#bnumber output').textContent = '';
}

const toBoard = () => {
  const near = room === 'home';
  if (!near) history.pushState(null, '', '#viewer');
  enter('home');
  panel.scrollIntoView({ block: 'start', behavior: calm() || !near ? 'instant' : 'smooth' });
};

$('#first').addEventListener('click', (e) => {
  const slot = e.target.closest('.slots a');
  if (!slot || e.metaKey || e.ctrlKey || e.shiftKey) return;
  e.preventDefault();
  go(Number(slot.dataset.n), { play: !calm(), push: true });
  toBoard();
});
$('#jump').onsubmit = (e) => {
  e.preventDefault();
  go(Number($('#jumpto').value), { play: !calm(), push: true });
  toBoard();
};

$('.sign').addEventListener('click', (e) => {
  const row = e.target.closest('a[data-board]');
  if (!row || e.metaKey || e.ctrlKey || e.shiftKey) return;
  e.preventDefault();
  select(row.dataset.board, { play: !calm(), push: true });
  if (panel.getBoundingClientRect().top > innerHeight * 0.6 || panel.getBoundingClientRect().bottom < 200) {
    panel.scrollIntoView({ block: 'start', behavior: calm() ? 'auto' : 'smooth' });
  }
});

const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

playButton.onclick = () => (viewer.playing ? viewer.pause() : viewer.play());
$('#back').onclick = (e) => { viewer.pause(); viewer.toStep(viewer.walk.time - (e.shiftKey ? 100 : 1)); };
$('#forward').onclick = (e) => { viewer.pause(); viewer.toStep(viewer.walk.time + (e.shiftKey ? 100 : 1)); };
$('#speed').onchange = (e) => { viewer.rate = Number(e.target.value); };
$('#fit').onclick = () => viewer.fit();
$('#in').onclick = () => viewer.zoom(1.4);
$('#out').onclick = () => viewer.zoom(1 / 1.4);
scrub.oninput = () => { const to = scrub.value / 1000; viewer.pause(); viewer.seek(to); };
$('#goto').onsubmit = (e) => {
  e.preventDefault();
  const n = Number($('#gotostep').value);
  if (!Number.isFinite(n) || n < 0) return;
  viewer.pause();
  viewer.toStep(Math.min(n, 5e6));
};
panel.addEventListener('keydown', (e) => {
  if (e.target.matches('input, select, textarea')) return;
  const act = { ' ': playButton, ArrowLeft: $('#back'), ArrowRight: $('#forward') }[e.key];
  if (!act || (e.key === ' ' && e.target.matches('button'))) return;
  e.preventDefault();
  act.onclick(e);
});

// Editing the start.

function edit(on) {
  viewer.editing = on;
  $('#edit').setAttribute('aria-pressed', on);
  panel.classList.toggle('editing', on);
  verdict.hidden = !on;
  if (on) {
    verdict.textContent = t('edit_hint');
    viewer.pause();
    viewer.fit();
    viewer.toStep(0);
  }
}
$('#edit').onclick = () => {
  const on = !viewer.editing;
  if (!on && viewer.board.edited) viewer.load(current, current.end);
  edit(on);
};
let editing = 0;
viewer.onEdit = async (board) => {
  const mine = ++editing;
  viewer.load(board, 60000);
  verdict.textContent = t('checking');
  const answer = await ask('judge', board);
  if (mine !== editing) return;
  verdict.textContent = t('black_squares_verdict', { n: board.black.length, verdict: say(answer) });
  if (answer.verdict === 'highway') viewer.end = Math.max(12000, Math.round(answer.from * 1.25));
};

const say = (a) => ({
  highway: t('verdict_highway', { step: num(a.from ?? 0) }),
  spiral: t('verdict_spiral'),
  open: t('verdict_open', { steps: num(a.steps ?? 0) }),
  rejected: t('verdict_rejected', { why: a.why }),
  error: t('verdict_error', { why: a.why }),
}[a.verdict]);

// --- details of a board --------------------------------------------------------

for (const button of $$('.board [data-check]')) {
  button.onclick = async () => {
    const id = button.dataset.check, out = button.nextElementSibling;
    out.textContent = t('checking');
    const answer = await ask('check', boards.get(id) ?? current, await certificate(id));
    out.textContent = answer.verdict === 'spiral'
      ? t('check_passed', { ms: ms(answer.ms), labels: num(answer.facts.labels), differ: num(answer.facts.differ) })
      : say(answer);
  };
}
for (const button of $$('[data-copy]')) {
  button.onclick = async () => {
    const said = button.textContent;
    try {
      await navigator.clipboard.writeText($(button.dataset.copy).textContent);
      button.textContent = t('copied');
    } catch {
      getSelection().selectAllChildren($(button.dataset.copy));
      button.textContent = t('selected_copy');
    }
    setTimeout(() => { button.textContent = said; }, 1600);
  };
}

// --- comparison table ------------------------------------------------------------

for (const head of $$('.compare th button')) {
  head.onclick = () => {
    const th = head.closest('th'), body = $('.compare tbody');
    const down = th.getAttribute('aria-sort') === 'ascending';
    for (const other of $$('.compare th')) other.removeAttribute('aria-sort');
    th.setAttribute('aria-sort', down ? 'descending' : 'ascending');
    const value = (row) => {
      const v = row.cells[th.cellIndex].dataset.value;
      return Number.isNaN(Number(v)) ? v : Number(v);
    };
    const rows = [...body.rows].sort((a, b) => {
      const p = value(a), q = value(b);
      return (p > q ? 1 : p < q ? -1 : 0) * (down ? -1 : 1);
    });
    body.append(...rows);
  };
}
$('.compare tbody').addEventListener('click', (e) => {
  const link = e.target.closest('a[data-board]');
  if (!link) return;
  e.preventDefault();
  select(link.dataset.board, { play: !calm(), push: true });
  toBoard();
});

// --- a start for every number --------------------------------------------------------

connect(boards.get('12'), (board, n, steps) => {
  extra(
    board,
    steps + 60000,
    steps ? t('climb_credit_way') : t('climb_credit_cai'),
    steps ? t('climb_verdict', { count: steps, steps: num(steps) }) : t('climb_verdict_zero'),
  );
});

// --- what is proved ------------------------------------------------------------------

/** The main results, all of them, or those checked in one way. */
function show(how) {
  for (const b of $$('.choose button')) b.setAttribute('aria-pressed', b.dataset.how === how);
  $('.results').dataset.show = how;
  for (const row of $$('.results tr[data-how]')) row.hidden = how === 'top' ? !('top' in row.dataset) : Boolean(how) && row.dataset.how !== how;
  for (const body of $$('.results tbody')) body.hidden = ![...body.rows].some((r) => r.dataset.how && !r.hidden);
}
for (const button of $$('.choose button')) button.onclick = () => show(button.dataset.how);
show('top');

// --- all starts with 10, 11 and 12 squares -------------------------------------------

const lists = {};
for (const box of $$('.thumbs[data-starts]')) box.addEventListener('click', async (e) => {
  const button = e.target.closest('[data-start]');
  if (!button) return;
  const file = box.dataset.starts;
  lists[file] ??= fetch(i18n.asset(file)).then((r) => r.json());
  const i = Number(button.dataset.start), start = (await lists[file]).starts[i];
  extra(start, start.settles + 60000, start.by, t('thumb_verdict', { index: i + 1, settles: num(start.settles) }));
  button.setAttribute('aria-pressed', 'true');
});

// --- the busy ant ----------------------------------------------------------------------

let slow;
$('.busy').onclick = async (e) => {
  const button = e.target.closest('[data-slow]');
  if (!button) return;
  slow ??= fetch(i18n.asset('data/busy.json')).then((r) => r.json());
  const start = (await slow).starts[Number(button.dataset.slow)];
  const place = button.closest('td'), R = $$('.busy thead tr:last-child th')[place.cellIndex - 1].textContent;
  extra(
    start,
    start.steps + 20000,
    button.nextElementSibling.textContent,
    t(place.matches('.open') ? 'busy_verdict_open' : 'busy_verdict_final', {
      step: num(start.steps),
      n: place.parentNode.cells[0].textContent,
      R,
      title: button.title,
    }),
  );
};

// --- a start that takes long ---------------------------------------------------------

for (const button of $$('[data-watch]')) {
  button.onclick = async () => {
    const d = await fetch(i18n.asset(button.dataset.watch)).then((r) => r.json());
    const black = [], [left, top] = d.corner;
    d.rows.forEach((r, j) => [...r].forEach((c, i) => { if (c === 'X') black.push([left + i, top - j]); }));
    extra({ black, ant: d.ant, heading: d.heading }, d.T + 20000, d.credit, t('delay_verdict', { step: num(d.T) }));
  };
}

// --- check a board of your own --------------------------------------------------------

function readBoard(text) {
  text = text.replace(/[−–]/g, '-');
  try {
    const d = JSON.parse(text);
    const black = Array.isArray(d) ? d : d.black ?? d.cells ?? d.seed;
    if (Array.isArray(black) && black.every((c) => Array.isArray(c) && c.length === 2)) {
      const h = d.heading ?? d.dir;
      return { black, ant: d.pos ?? d.ant ?? d.start, heading: Number.isInteger(h) ? h & 3 : undefined };
    }
  } catch { /* not JSON */ }
  const rows = text.split('\n').map((r) => r.trimEnd()).filter(Boolean);
  const pose = (rows[0] ?? '').trim().split(/\s+/).map(Number);
  if (rows.length > 1 && pose.length === 3 && pose.every(Number.isInteger) && pose[2] >= 0 && pose[2] < 4 && rows.slice(1).every((r) => /^[X.]+$/.test(r))) {
    const [row, column, heading] = pose, black = [];
    rows.slice(1).forEach((r, j) => [...r].forEach((c, i) => { if (c === 'X') black.push([i - column, row - j]); }));
    return { black, ant: [0, 0], heading };
  }
  if (rows.length > 1 && rows.every((r) => /^[xX#█1.·0_ -]+$/.test(r)) && rows.some((r) => /[xX#█]/.test(r))) {
    const black = [];
    rows.forEach((r, j) => [...r].forEach((c, i) => { if (/[xX#█1]/.test(c)) black.push([i, -j]); }));
    return { black };
  }
  const [, count, list] = text.match(/^\s*(\d+)\s*:(.*)$/s) ?? [text, undefined, text];
  const n = (list.match(/-?\d+/g) ?? []).map(Number);
  if (!n.length || n.length % 2) return null;
  const black = [];
  for (let i = 0; i < n.length; i += 2) black.push([n[i], n[i + 1]]);
  return { black, count: count && Number(count) };
}

const form = $('#try');
form.onsubmit = async (e) => {
  e.preventDefault();
  const out = $('#tried'), text = form.squares.value.trim();
  const got = readBoard(text);
  const tell = (...parts) => out.replaceChildren(...parts);
  if (!got) { tell(t('parse_error')); return; }
  const unique = new Map(got.black.map((c) => [String(c), c.map(Number)]));
  const black = [...unique.values()];
  if (got.count && got.count !== black.length) {
    tell(t('count_mismatch', { count: num(got.count), actual: num(black.length) }));
    return;
  }
  if (black.length > 40000 || black.some(([x, y]) => Math.abs(x) > 2000 || Math.abs(y) > 2000)) {
    tell(t('limit_error'));
    return;
  }
  if (got.ant) { [form.x.value, form.y.value] = got.ant; }
  if (got.heading !== undefined) form.heading.value = got.heading;
  const board = { black, ant: [Number(form.x.value) || 0, Number(form.y.value) || 0], heading: Number(form.heading.value) };
  tell(t('checking'));
  const answer = await ask('judge', board);
  const line = document.createElement('p');
  line.className = `result ${answer.verdict}`;
  line.textContent = t('black_squares_verdict', { n: black.length, verdict: say(answer) });
  if (answer.verdict === 'spiral' && black.length < record) line.textContent += t('fewer_than_record', { record });
  const watch = document.createElement('button');
  watch.type = 'button';
  watch.textContent = t('watch_run');
  watch.onclick = () => {
    extra(board, answer.verdict === 'highway' ? Math.max(12000, Math.min(Math.round(answer.from * 1.25), answer.from + 90000)) : 80000, t('your_start'), say(answer));
    viewer.play();
  };
  const parts = [line, watch];
  if (answer.verdict === 'spiral') {
    const report = document.createElement('a');
    const body = `Ant: (${board.ant.join(', ')}), heading ${HEADINGS[board.heading]}\nBlack squares: ${black.map((c) => `(${c.join(', ')})`).join(' ')}\n\nFound by:\nFirst published at:\n`;
    report.href = `${form.dataset.repo}/issues/new?${new URLSearchParams({ title: `A start with ${black.length} black squares`, body })}`;
    report.textContent = t('report_github');
    parts.push(report);
  }
  tell(...parts);
};
$('#fill').onclick = () => {
  const { black, ant, heading } = viewer.board;
  form.squares.value = black.map((c) => c.join(' ')).join('\n');
  [form.x.value, form.y.value] = ant;
  form.heading.value = heading;
  form.squares.focus();
};

// --- the proof ---------------------------------------------------------------------------

const folding = new Folding($('#folding'));
const slide = $('#fold');
slide.oninput = () => { folding.amount = slide.value / 100; folding.draw(); };
const foldBoard = boards.get(slide.dataset.board);
new IntersectionObserver(async ([e], seen) => {
  if (!e.isIntersecting) return;
  seen.disconnect();
  folding.load(foldBoard, await certificate(foldBoard.id));
}, { rootMargin: '400px' }).observe($('#folding'));

$('#checkall').onclick = async () => {
  const body = $('#checked');
  body.closest('table').hidden = false;
  body.replaceChildren();
  for (const [id, b] of boards) {
    const answer = await ask('check', b, await certificate(id));
    const f = answer.facts;
    const row = body.insertRow();
    const cells = answer.verdict === 'spiral'
      ? [b.black.length, b.credit, num(f.from), num(f.labels), num(f.read), num(f.differ), t('checkall_passed', { ms: ms(answer.ms) })]
      : [b.black.length, b.credit, '', '', '', '', say(answer)];
    for (const c of cells) row.insertCell().textContent = c;
  }
};

// --- updates --------------------------------------------------------------------------------

const ago = (iso) => i18n.ago(iso);
const stamp = (iso) => i18n.stamp(iso);
const UPSTREAM_WATCH = 'https://nasqret.github.io/langton/data/watch.json';
const fetchWatch = async () => {
  for (const url of [i18n.asset('data/watch.json'), UPSTREAM_WATCH]) {
    try {
      const r = await fetch(url, { cache: 'no-cache' });
      if (r.ok) return await r.json();
    } catch { /* try fallback */ }
  }
  throw new Error('watch.json unavailable');
};

fetchWatch().then((w) => {
  for (const el of $$('.swept')) {
    el.textContent = ago(w.time);
    el.title = stamp(w.time);
  }
  $('#sources').replaceChildren(...w.sources.map((s) => {
    const row = document.createElement('tr');
    const name = row.insertCell(), found = row.insertCell(), state = row.insertCell();
    const a = document.createElement('a');
    a.href = s.url;
    a.textContent = s.name;
    name.append(a);
    found.textContent = s.ok ? num(s.items) : '';
    state.textContent = s.ok ? t('source_read') : t('source_missed', { error: s.error });
    row.className = s.ok ? '' : 'missed';
    return row;
  }));
  const fresh = w.leads.filter((l) => l.status === 'new');
  const list = $('#leads');
  if (fresh.length) {
    list.replaceChildren(...fresh.map((l) => {
      const li = document.createElement('li');
      const a = document.createElement('a');
      a.href = l.url;
      a.rel = 'nofollow noopener';
      a.textContent = l.url.replace(/^https?:\/\//, '');
      const note = document.createElement('span');
      note.textContent = l.changed
        ? t('lead_changed', { source: l.source, time: stamp(l.changed) })
        : t('lead_seen', { source: l.source, time: stamp(l.seen) });
      li.append(a, note);
      if (l.best && !l.changed) {
        const best = document.createElement('strong');
        best.textContent = t('lead_best', { best: l.best });
        li.append(best);
      }
      return li;
    }));
    const best = Math.min(...fresh.filter((l) => !l.changed || l.board).map((l) => l.best ?? Infinity));
    if (best < record) {
      const flag = $('#flag');
      flag.hidden = false;
      $('#flagcount').textContent = best;
    }
  }
}).catch(() => {
  for (const el of $$('.swept')) el.textContent = t('sweep_unavailable');
});

// --- start -----------------------------------------------------------------------------------

const wanted = () => decodeURIComponent(location.hash.slice(1));
function follow() {
  const id = wanted();
  if (boards.has(id)) select(id, { play: !calm() });
  else if (slots.has(Number(id))) go(Number(id), { play: !calm() });
  else return visit(id || 'top') && false;
  enter('home');
  return true;
}
addEventListener('hashchange', follow);
for (const a of $$('a[href^="#"]')) a.addEventListener('click', () => { if (a.hash === location.hash) follow(); });
if (!follow() || !current) select([...boards.keys()][0], { play: !calm() && room === 'home' });
if (calm()) viewer.seek(1);
