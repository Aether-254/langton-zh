import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createI18n } from '../site/js/i18n.js';

const zhUi = JSON.parse(readFileSync(new URL('../i18n/zh-CN/ui.json', import.meta.url), 'utf8'));
const enUi = JSON.parse(readFileSync(new URL('../i18n/en/ui.json', import.meta.url), 'utf8'));

const en = createI18n({
  locale: 'en',
  intlLocale: 'en-GB',
  assetPrefix: '',
  headings: ['north', 'east', 'south', 'west'],
  messages: enUi.js,
});

const zh = createI18n({
  locale: 'zh-CN',
  intlLocale: 'zh-CN',
  assetPrefix: '../',
  headings: ['北', '东', '南', '西'],
  messages: zhUi.js,
});

assert.equal(en.t('play'), 'Play');
assert.equal(zh.t('play'), '播放');
assert.equal(en.t('climb_verdict', { count: 1, steps: '1' }), 'After 1 step the ant reaches Cai’s 12 squares, then it spirals forever.');
assert.equal(en.t('climb_verdict', { count: 5, steps: '5' }), 'After 5 steps the ant reaches Cai’s 12 squares, then it spirals forever.');
assert.equal(zh.t('pose', { x: 1, y: 2, heading: zh.heading(0) }), '(1, 2) 朝向北');

assert.equal(en.asset('data/watch.json'), 'data/watch.json');
assert.equal(zh.asset('data/watch.json'), '../data/watch.json');
assert.equal(zh.asset('https://example.org/x.json'), 'https://example.org/x.json');

const now = Date.parse('2026-12-26T12:00:00Z');
assert.equal(en.ago('2026-12-26T11:59:30Z', now), 'just now');
assert.equal(zh.ago('2026-12-26T11:59:30Z', now), '刚刚');
assert.equal(zh.ago('2026-12-26T11:30:00Z', now), '30 分钟前');
assert.equal(zh.ms(0.4), '不足 1 ms');
assert.equal(zh.ms(12.6), '13 ms');

console.log('site/js/i18n.js checks passed.');
