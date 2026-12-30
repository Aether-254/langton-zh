// The page builds each start from boards.json, lets a plain ant walk and measures where the highway begins.
import { Viewer } from '../js/viewer.js';
import { Walk } from '../js/ant.js';

const $ = (s) => document.querySelector(s);
const bundle = (() => {
  const el = document.getElementById('ask-i18n');
  if (!el) return {};
  try { return JSON.parse(el.textContent); } catch { return {}; }
})();
const locale = bundle.locale || 'en-US';
const msg = bundle.messages || {};
const fmt = (key, fallback, params = {}) =>
  String(msg[key] ?? fallback).replace(/\{([a-zA-Z0-9_]+)\}/g, (_, k) => String(params[k] ?? ''));
const number = (n) => n.toLocaleString(locale);
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const say = (el, text) => { if (el.textContent !== text) el.textContent = text; };
const move = (squares, dx, dy) => squares.map(([x, y]) => [x + dx, y + dy]);
const parts = await (await fetch(new URL('boards.json', import.meta.url))).json();

const switcher = document.querySelector('[data-locale-switch]');
if (switcher) {
  switcher.addEventListener('change', () => {
    const opt = switcher.selectedOptions[0];
    if (opt && opt.dataset.locale) {
      try { localStorage.setItem('langton-locale', opt.dataset.locale); } catch {}
    }
    if (switcher.value) location.href = switcher.value + location.hash;
  });
}

const remainder = (word) => {
  const r = parts.remainder;
  const place = (d, k) => move(r.digit, 56 * k + d * r.one[0], 56 * k + d * r.one[1]);
  return [r.first, ...[...word].flatMap((d, k) => place(Number(d), k)), ...move(r.last, 56 * word.length, 56 * word.length)];
};

/** The first step from which the turns repeat every 104 steps up to step n, and the shift of the last 104 steps. */
function measure(board, n) {
  const walk = new Walk(board), turns = new Uint8Array(n);
  walk.run(n - 104, turns);
  const { x, y } = walk;
  walk.run(104, turns, n - 104);
  let i = n - 105;
  while (i >= 0 && turns[i] === turns[i + 104]) i--;
  return { from: i + 1, shift: [walk.x - x, walk.y - y] };
}

/** The first step at which x + y is greater than sum. */
function passed(board, sum) {
  const walk = new Walk(board);
  while (walk.x + walk.y <= sum) walk.run(1);
  return walk.time;
}

function player(name, changed) {
  const play = $(`#${name}-play`), time = $(`#${name}-time`), verdict = $(`#${name}-verdict`);
  const me = { from: 0, text: '' };
  me.viewer = new Viewer($(`#${name}-board`), (v) => {
    if (!v.walk) return;
    play.setAttribute('aria-pressed', v.playing);
    say(play, v.playing ? (msg.pause || 'Pause') : (msg.play || 'Play'));
    say(time, fmt('step', 'Step {step}', { step: number(v.walk.time) }));
    const done = v.walk.time >= me.from + 208;
    const begins = !done && me.early && v.walk.time >= me.from;
    verdict.hidden = !done && !begins;
    if (done || begins) say(verdict, done ? me.text : me.early);
    changed?.(v, done);
  });
  me.viewer.rate = 1.6;
  play.onclick = () => { me.before?.(); if (me.viewer.playing) me.viewer.pause(); else me.viewer.play(); };
  $(`#${name}-jump`).onclick = () => { me.before?.(); me.viewer.pause(); me.viewer.fit(); me.viewer.toStep(me.jump); };
  me.load = (black, end, start, measured) => {
    const board = { black, ant: [0, 0], heading: 0 }, was = me.viewer.playing;
    me.viewer.pause();
    Object.assign(me, measure(board, end));
    measured?.();
    me.viewer.load(board, end);
    if (calm) me.viewer.toStep(end); else if (start || was) me.viewer.play();
  };
  return me;
}

// --- dividing by three
const exits = [...document.querySelectorAll('.exits li')], digits = $('#n-digits'), field = $('#n');
let far = 0, last = 0;      // how far to the upper right the ant has been: the digits behind it are read
const divide = player('n', (v, done) => {
  const { x, y, time } = v.walk;
  far = Math.max(time < last ? 0 : far, (x + y) / 2);
  last = time;
  [...digits.children].forEach((li, k) => li.classList.toggle('past', done || far > 56 * k + 118));
  for (const li of exits) li.classList.toggle('on', done && Number(li.dataset.r) === divide.answer);
});
const WAY = { '2,2': 0, '-2,2': 1, '2,-2': 2 };
const SAID = [
  msg.way_0 || 'straight on',
  msg.way_1 || 'to the left',
  msg.way_2 || 'to the right',
];
let shown = 11, typed;
/** The number in the field, or 0 if it is not a whole number from 1 to 2047. */
const whole = () => (/^\s*\d{1,4}\s*$/.test(field.value) && Number(field.value) <= 2047 ? Number(field.value) : 0);
function showNumber(start) {
  const n = shown = whole() || shown, word = n.toString(2), black = remainder(word);
  field.value = n;
  field.removeAttribute('aria-invalid');
 
  digits.replaceChildren(...[...word].map((d) => Object.assign(document.createElement('li'), { textContent: d })));
  const long = { black, ant: [0, 0], heading: 0 }, first = measure(long, 9000 + 17000 * word.length);
  divide.answer = WAY[first.shift.join()];
  divide.text = divide.answer === undefined
    ? (msg.no_answer || 'No answer')
    : divide.answer
      ? fmt('verdict_rem', 'The highway goes {way}: {n} = 3 · {q} + {r}', {
          way: SAID[divide.answer], n: number(n), q: number((n - divide.answer) / 3), r: divide.answer,
        })
      : fmt('verdict_exact', 'The highway goes {way}: {n} = 3 · {q}', {
          way: SAID[divide.answer], n: number(n), q: number(n / 3),
        });
  // With zeros at the end the highway can begin before the ant has come to them. The answer counts when the last digit is behind the ant.
  const read = passed(long, 112 * word.length + 147), end = Math.max(first.from, read) + 104 * 16;
  divide.load(black, end, start, () => { divide.from = Math.max(divide.from, read); });
  divide.jump = end;
}
/** Before anything moves, the field and the walk belong to the same number. */
divide.before = () => { clearTimeout(typed); $('#n-hint').hidden = Boolean(whole()); if (whole() !== shown) showNumber(false); };
field.oninput = () => {
  clearTimeout(typed);
  field.setAttribute('aria-invalid', !whole());
  $('#n-hint').hidden = Boolean(whole());
  if (whole()) typed = setTimeout(divide.before, 250); else divide.viewer.pause();
};
field.onchange = () => divide.before();
$('#n-any').onclick = () => { field.value = 1 + Math.floor(Math.random() * 2047); showNumber(true); };

showNumber(true);
