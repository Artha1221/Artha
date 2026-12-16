// Password craft enhancements for Artha auth & security password fields:
// 1. Reward early, punish late  2. Inline common-password check  3. Chunked passphrase suggestion
// 4. Perimeter closure stroke   5. Monospace continuity morph    6. Subtle Web Audio redundancy cues
// 7. Frosted privacy glass      8. Peeking character that tracks typing & looks away when revealed

const WORDS = [
  'Amber', 'Arcade', 'Aspen', 'Atlas', 'Birch', 'Breeze', 'Canyon', 'Cedar',
  'Cinder', 'Cloud', 'Cobalt', 'Comet', 'Coral', 'Crest', 'Dawn', 'Delta',
  'Drift', 'Dune', 'Echo', 'Ember', 'Fable', 'Falcon', 'Fern', 'Fjord',
  'Flint', 'Frost', 'Gale', 'Glade', 'Granite', 'Grove', 'Harbor', 'Haven',
  'Horizon', 'Indigo', 'Ivory', 'Jasper', 'Juniper', 'Kestrel', 'Lagoon', 'Lantern',
  'Lark', 'Linden', 'Lotus', 'Marble', 'Meadow', 'Meridian', 'Mist', 'Moth',
  'Nebula', 'Nectar', 'Nimbus', 'Ochre', 'Onyx', 'Orchid', 'Osprey', 'Pebble',
  'Pine', 'Plume', 'Prism', 'Quartz', 'Quill', 'Raven', 'Ridge', 'River',
  'Saffron', 'Sequoia', 'Silver', 'Slate', 'Solar', 'Spruce', 'Summit', 'Velvet',
];

const COMMON = new Set([
  'password', 'password1', 'password1!', 'password12', 'password123', 'password1234',
  'passw0rd', 'p@ssword1', 'p@ssw0rd', 'p@ssword123', '12345678', '123456789', '1234567890',
  '12345678901', 'qwerty123', 'qwerty1234', 'qwertyuiop', 'admin1234', 'admin12345',
  'welcome123', 'welcome1234', 'letmein123', 'letmein1234', 'iloveyou12', 'iloveyou123',
  'abc1234567', '0000000000', '1111111111', 'artha12345', 'arthapassword', 'india12345',
  'changeme12', 'football12', 'monkey1234', 'dragon1234', 'trustno123', 'sunshine12',
]);

const EYE_OPEN = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.8-7 10-7 10 7 10 7-3.8 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
const EYE_OFF = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17.94 17.94A10.94 10.94 0 0 1 12 19c-6.2 0-10-7-10-7a18.5 18.5 0 0 1 5.06-5.94M9.9 4.24A10.8 10.8 0 0 1 12 4c6.2 0 10 7 10 7a18.6 18.6 0 0 1-2.16 3.19M14.12 14.12a3 3 0 1 1-4.24-4.24M2 2l20 20"/></svg>';
const KEY_ICO = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 2l-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4"/></svg>';
const COPY_ICO = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>';
const CHECK_ICO = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12l4 4L19 6"/></svg>';

const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

let audioCtx = null;
function playCue(kind) {
  if (reducedMotion()) return;
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    audioCtx ||= new Ctx();
    if (audioCtx.state === 'suspended') audioCtx.resume();
    const now = audioCtx.currentTime;
    const tone = (freq, start, dur, vol = 0.032, type = 'sine') => {
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, now + start);
      gain.gain.setValueAtTime(0.0001, now + start);
      gain.gain.exponentialRampToValueAtTime(vol, now + start + 0.012);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + start + dur);
      osc.connect(gain);
      gain.connect(audioCtx.destination);
      osc.start(now + start);
      osc.stop(now + start + dur + 0.02);
    };
    if (kind === 'tick') tone(540, 0, 0.045, 0.014, 'triangle');
    else if (kind === 'toggle') tone(440, 0, 0.055, 0.02, 'sine');
    else if (kind === 'suggest') { tone(523.25, 0, 0.07, 0.024); tone(659.25, 0.055, 0.09, 0.024); }
    else if (kind === 'close') { tone(587.33, 0, 0.08, 0.026); tone(880, 0.065, 0.14, 0.028); }
    else if (kind === 'warn') tone(196, 0, 0.14, 0.032, 'triangle');
    else if (kind === 'done') { tone(523.25, 0, 0.08, 0.026); tone(659.25, 0.07, 0.08, 0.026); tone(783.99, 0.14, 0.16, 0.03); }
  } catch { /* audio optional */ }
}

function generateChunkedPassword() {
  const buf = new Uint32Array(4);
  crypto.getRandomValues(buf);
  const picks = [0, 1, 2].map(i => WORDS[buf[i] % WORDS.length]);
  const digit = (buf[3] % 8) + 2; // 2-9 (unambiguous vs 0/1)
  return `${picks[0]}-${picks[1]}-${picks[2]}-${digit}`;
}

function isCommonPassword(val, form) {
  const low = val.trim().toLowerCase();
  if (low.length < 4) return false;
  if (COMMON.has(low)) return true;
  if (/^(.)\1{5,}$/.test(low)) return true;
  if ('01234567890123456789'.includes(low) && low.length >= 6) return true;
  if ('abcdefghijklmnopqrstuvwxyz'.includes(low) && low.length >= 6) return true;
  const stripped = low.replace(/[!@#$%^&*0-9]+$/g, '');
  if (stripped.length >= 6 && COMMON.has(stripped)) return true;
  const emailVal = form?.querySelector('input[type="email"]')?.value?.trim().toLowerCase() || '';
  const local = emailVal.split('@')[0];
  if (local && local.length >= 4 && low.includes(local) && low.length < local.length + 5) return true;
  return false;
}

function makeMascot() {
  const el = document.createElement('span');
  el.className = 'pw-mascot';
  el.setAttribute('aria-hidden', 'true');
  el.innerHTML = `<svg width="36" height="24" viewBox="0 0 36 24" fill="none">
    <path class="pw-m-body" d="M5 24C5 13 10 6 18 6s13 7 13 18" stroke="currentColor" stroke-width="1.6"/>
    <g class="pw-m-eyes">
      <circle class="pw-m-eye" cx="13.5" cy="15.5" r="1.7" fill="currentColor"/>
      <circle class="pw-m-eye" cx="22.5" cy="15.5" r="1.7" fill="currentColor"/>
    </g>
    <g class="pw-m-happy">
      <path d="M11 16.5c1-2.2 3.8-2.2 4.8 0" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
      <path d="M20.2 16.5c1-2.2 3.8-2.2 4.8 0" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
    </g>
    <g class="pw-m-paws">
      <circle cx="11" cy="22.5" r="2.6" class="pw-m-paw" stroke="currentColor" stroke-width="1.5"/>
      <circle cx="25" cy="22.5" r="2.6" class="pw-m-paw" stroke="currentColor" stroke-width="1.5"/>
    </g>
  </svg>`;
  return el;
}

function makeClosureRing() {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('class', 'pw-closure');
  svg.setAttribute('aria-hidden', 'true');
  const rect = document.createElementNS(ns, 'rect');
  rect.setAttribute('x', '1');
  rect.setAttribute('y', '1');
  rect.setAttribute('rx', '8');
  rect.setAttribute('ry', '8');
  rect.setAttribute('fill', 'none');
  rect.setAttribute('pathLength', '100');
  svg.appendChild(rect);
  return { svg, rect };
}

export function initPasswordCraft() {
  const inputs = [...document.querySelectorAll('.workspace-account input[type="password"]')];
  if (!inputs.length) return;

  inputs.forEach(input => {
    if (input.dataset.pwCraftInit) return;
    input.dataset.pwCraftInit = '1';

    const control = input.closest('.field__control');
    const field = input.closest('.field');
    const form = input.closest('form');
    if (!control || !field) return;

    const isNew = input.autocomplete === 'new-password' || Number(input.minLength) >= 10;
    const minLen = Number(input.minLength) > 0 ? Number(input.minLength) : 10;
    const help = document.getElementById(input.getAttribute('aria-describedby') || '');

    // Materiality: frosted privacy glass surface on password control
    control.classList.add('pw-glass', 'is-masked');
    input.classList.add('pw-mono');

    // Anthropomorphism: peeking character perched on top-right of the field
    const mascot = makeMascot();
    control.appendChild(mascot);

    // Closure: perimeter progress SVG ring (for creation/new-password fields)
    let ring = null;
    if (isNew) {
      ring = makeClosureRing();
      control.appendChild(ring.svg);
      const syncRing = () => {
        const w = Math.max(2, control.clientWidth - 2);
        const h = Math.max(2, control.clientHeight - 2);
        ring.svg.setAttribute('viewBox', `0 0 ${w + 2} ${h + 2}`);
        ring.rect.setAttribute('width', String(w));
        ring.rect.setAttribute('height', String(h));
      };
      syncRing();
      new ResizeObserver(syncRing).observe(control);
    }

    // Upgrade Show/Hide button to crisp Eye SVG + Continuity reveal morph
    const oldReveal = control.querySelector('[data-reveal-password]');
    let revealBtn = oldReveal;
    if (oldReveal) {
      // Replace node to detach site.js plain-text toggle and own continuity animation cleanly
      revealBtn = oldReveal.cloneNode(false);
      revealBtn.className = 'field__reveal pw-icon-btn';
      revealBtn.innerHTML = EYE_OPEN;
      revealBtn.setAttribute('aria-label', 'Show password');
      revealBtn.setAttribute('title', 'Show password');
      oldReveal.replaceWith(revealBtn);
    }

    let copyBtn = null;
    let suggestBtn = null;
    let wasClosed = false;
    let wasCommon = false;
    let hasBlurred = false;

    const setMascotEyes = (xPx, yPx) => {
      const eyes = mascot.querySelector('.pw-m-eyes');
      if (eyes) eyes.style.transform = `translate(${xPx}px, ${yPx}px)`;
    };

    const setVisible = (show, silent = false) => {
      const prev = input.type === 'text';
      if (prev === show) return;
      input.type = show ? 'text' : 'password';
      control.classList.toggle('is-masked', !show);
      control.classList.toggle('is-revealed', show);
      mascot.classList.toggle('is-averted', show);
      if (revealBtn) {
        revealBtn.setAttribute('aria-pressed', String(show));
        revealBtn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
        revealBtn.setAttribute('title', show ? 'Hide password' : 'Show password');
        revealBtn.innerHTML = show ? EYE_OFF : EYE_OPEN;
      }
      if (!reducedMotion()) {
        input.classList.remove('pw-morph');
        void input.offsetWidth;
        input.classList.add('pw-morph');
      }
      if (!silent) playCue('toggle');
    };

    revealBtn?.addEventListener('click', () => setVisible(input.type === 'password'));

    // Chunking: one-click strong passphrase suggestion + copy button on new-password fields
    if (isNew) {
      copyBtn = document.createElement('button');
      copyBtn.type = 'button';
      copyBtn.className = 'pw-copy-btn pw-icon-btn';
      copyBtn.hidden = true;
      copyBtn.setAttribute('aria-label', 'Copy password');
      copyBtn.setAttribute('title', 'Copy password');
      copyBtn.innerHTML = COPY_ICO;
      control.appendChild(copyBtn);

      copyBtn.addEventListener('click', async () => {
        try {
          await navigator.clipboard.writeText(input.value);
          copyBtn.innerHTML = CHECK_ICO;
          playCue('toggle');
          setTimeout(() => { copyBtn.innerHTML = COPY_ICO; }, 1600);
        } catch { /* fallback ignored */ }
      });

      suggestBtn = document.createElement('button');
      suggestBtn.type = 'button';
      suggestBtn.className = 'pw-suggest';
      suggestBtn.hidden = true;
      suggestBtn.innerHTML = `${KEY_ICO}<span>Use a strong password</span>`;
      field.insertBefore(suggestBtn, help || null);

      // Hide legacy redundant static note right below new-password if present
      const nextNote = field.nextElementSibling;
      if (nextNote?.classList.contains('field__note')) nextNote.hidden = true;

      suggestBtn.addEventListener('mousedown', e => e.preventDefault());
      suggestBtn.addEventListener('click', () => {
        input.value = generateChunkedPassword();
        suggestBtn.hidden = true;
        copyBtn.hidden = false;
        control.classList.add('has-copy');
        setVisible(true, true);
        playCue('suggest');
        evaluate(false);
        input.focus();
      });
    }

    const evaluate = (punish) => {
      const val = input.value;
      const len = val.length;
      const track = Math.min(3.2, (len / Math.max(minLen, 12)) * 3.2) - 1.6;
      if (input.type === 'password') setMascotEyes(len ? +track.toFixed(2) : 0, len ? 0.6 : 0);

      if (!isNew) return;
      if (suggestBtn) suggestBtn.hidden = len > 0 || document.activeElement !== input;
      if (copyBtn && !len) { copyBtn.hidden = true; control.classList.remove('has-copy'); }

      const common = isCommonPassword(val, form);
      const closed = len >= minLen && !common;
      const progress = !len ? 0 : common ? Math.min(38, Math.round((len / minLen) * 38)) : closed ? 100 : Math.min(92, Math.round((len / minLen) * 92));

      if (ring) {
        ring.rect.style.strokeDashoffset = String(100 - progress);
        control.classList.toggle('is-closed', closed);
        control.classList.toggle('is-warn', common || (punish && len > 0 && len < minLen));
      }
      mascot.classList.toggle('is-warn', common);
      mascot.classList.toggle('is-ready', closed);

      // Reward early, punish late: progress while typing, immediate inline catch for common passwords
      input.setCustomValidity(common ? 'This password is too common.' : '');
      if (!help) return;
      help.classList.remove('is-progress', 'is-ok');
      if (!len) {
        if (!punish) help.textContent = '';
      } else if (common) {
        help.textContent = 'This password is too common.';
        input.setAttribute('aria-invalid', 'true');
        if (!wasCommon) playCue('warn');
      } else if (len < minLen) {
        const rem = minLen - len;
        if (punish) {
          help.textContent = `Use at least ${minLen} characters.`;
          input.setAttribute('aria-invalid', 'true');
        } else {
          help.classList.add('is-progress');
          help.textContent = `${rem} more ${rem === 1 ? 'character' : 'characters'}`;
          input.setAttribute('aria-invalid', 'false');
        }
      } else {
        help.textContent = '';
        input.setAttribute('aria-invalid', 'false');
        if (!wasClosed) playCue('close');
      }
      wasClosed = closed;
      wasCommon = common;
    };

    input.addEventListener('focus', () => {
      mascot.classList.add('is-awake');
      if (suggestBtn && !input.value) suggestBtn.hidden = false;
    });
    input.addEventListener('blur', () => {
      hasBlurred = true;
      mascot.classList.remove('is-awake');
      if (suggestBtn) suggestBtn.hidden = true;
      evaluate(true);
    });
    input.addEventListener('input', () => {
      if (input.value.length > 0 && isNew && !wasClosed) playCue('tick');
      evaluate(hasBlurred && input.value.length === 0);
    });

    // Happy mascot + completion chime when parent form signals success
    form?.addEventListener('artha:auth-success', () => {
      mascot.classList.remove('is-averted', 'is-warn');
      mascot.classList.add('is-happy');
      playCue('done');
    });
  });
}
