// Browser & Node-safe zero-dependency i18n runtime core for langton-zh.

const PLACEHOLDER = /\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g;

const DEFAULT_BUNDLE = {
  locale: 'en',
  intlLocale: 'en-GB',
  dir: 'ltr',
  assetPrefix: '',
  headings: ['north', 'east', 'south', 'west'],
  facts: {
    box: 'Box of the start',
    ant: 'Ant',
    ant_val: '{pos}, facing {heading}',
    settles: 'Pattern sets in at step',
    gain: 'Black squares gained per double lap',
    lap_growth: 'Extra steps per double lap',
  },
  messages: {},
};

export function createI18n(bundle = {}) {
  const cfg = {
    ...DEFAULT_BUNDLE,
    ...bundle,
    headings: bundle.headings ?? DEFAULT_BUNDLE.headings,
    facts: { ...DEFAULT_BUNDLE.facts, ...(bundle.facts ?? {}) },
    messages: { ...DEFAULT_BUNDLE.messages, ...(bundle.messages ?? {}) },
  };

  const t = (key, params = {}) => {
    let val = cfg.messages[key];
    if (val === undefined) return key;
    if (val && typeof val === 'object') {
      const n = params.count ?? params.n;
      if (n === 1 && 'one' in val) val = val.one;
      else if (n === 0 && 'zero' in val) val = val.zero;
      else if ('few' in val && [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100)) val = val.few;
      else val = val.other;
    }
    if (typeof val !== 'string') return String(val);
    return val.replace(PLACEHOLDER, (m, name) => (name in params ? String(params[name]) : m));
  };

  const num = (n) => Number(n).toLocaleString(cfg.intlLocale);

  const heading = (h) => cfg.headings[h] ?? DEFAULT_BUNDLE.headings[h] ?? String(h);

  const fact = (key, params) => {
    const val = cfg.facts[key] ?? key;
    if (!params) return val;
    return val.replace(PLACEHOLDER, (m, name) => (name in params ? String(params[name]) : m));
  };

  const asset = (relPath) => {
    if (/^(?:[a-z]+:|\/|#|\.\.\/)/i.test(relPath)) return relPath;
    return `${cfg.assetPrefix}${relPath}`;
  };

  const ago = (iso, nowMs = Date.now()) => {
    const m = Math.round((nowMs - new Date(iso).getTime()) / 60000);
    if (m < 2) return t('ago_now');
    if (m < 120) return t('ago_minutes', { n: m });
    if (m < 2880) return t('ago_hours', { n: Math.round(m / 60) });
    return t('ago_days', { n: Math.round(m / 1440) });
  };

  const stamp = (iso) => `${new Date(iso).toLocaleString(cfg.intlLocale, {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'UTC',
  })} UTC`;

  const ms = (elapsed) => (elapsed < 1 ? t('under_1ms') : t('ms', { ms: Math.round(elapsed) }));

  return {
    locale: cfg.locale,
    intlLocale: cfg.intlLocale,
    dir: cfg.dir,
    assetPrefix: cfg.assetPrefix,
    t,
    num,
    heading,
    fact,
    asset,
    ago,
    stamp,
    ms,
  };
}

function readInlineBundle() {
  if (typeof document === 'undefined') return {};
  const el = document.getElementById('i18n');
  if (!el) return {};
  try {
    return JSON.parse(el.textContent);
  } catch {
    return {};
  }
}

export const i18n = createI18n(readInlineBundle());

export function bindLocaleSwitcher(root = typeof document !== 'undefined' ? document : null) {
  if (!root) return;
  const select = root.querySelector('[data-locale-switch]');
  if (!select) return;
  select.addEventListener('change', () => {
    const target = select.value;
    if (!target) return;
    try {
      const opt = select.selectedOptions[0];
      if (opt?.dataset.locale) localStorage.setItem('langton-locale', opt.dataset.locale);
    } catch { /* ignore storage restrictions */ }
    location.href = target + location.hash;
  });
}
