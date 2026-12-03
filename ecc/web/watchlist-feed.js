// Signal News & Filings Feed rendered on /watchlist (My Watchlist or Market Signal Feed).

const QUICK_ADD = ['HDFCBANK', 'SUNPHARMA', 'TCS', 'RELIANCE', 'BSE', 'INFY'];
const FEED_TAGS = [
  'All',
  'Earnings',
  'Deals & Orders',
  'Presentations & Releases',
  'Corporate Actions',
  'Ratings & Regulatory',
  'Market News',
];

const tagTone = (it) => {
  if (it.isNoise) return '';
  if (it.tag === 'Earnings' || it.tag === 'Deals & Orders' || it.tag === 'Market News' || it.signal === 'high') return 'good';
  return 'warn';
};

export async function renderWatchlistFeed({ host, api, esc, watched, onQuickAdd }) {
  const syms = watched();
  const state = {
    mode: syms.length ? 'watchlist' : 'market',
    tag: 'All',
    q: '',
    includeNoise: false,
    limit: 24,
  };

  host.innerHTML = `
    <div class="wf-panel" data-wf-root>
      <div class="wf-head">
        <div>
          <span class="cr-eyebrow">DAILY SIGNAL FEED · DEDUPLICATED &amp; TAGGED</span>
          <h2>Signal News &amp; Filings Feed</h2>
          <p class="wf-sub" id="wf-sub"></p>
        </div>
        <div class="wf-head-right">
          <div class="wf-seg" role="group" aria-label="Feed scope">
            <button type="button" data-wf-mode="watchlist" aria-pressed="${state.mode === 'watchlist'}">My Watchlist (${syms.length})</button>
            <button type="button" data-wf-mode="market" aria-pressed="${state.mode === 'market'}">Market Signal Feed</button>
          </div>
          <a class="wf-btn" href="/screener">Find stocks in Screener →</a>
        </div>
      </div>

      ${!syms.length ? `<div class="wf-onboard">
        <span>Follow companies with <b>☆</b> from any company page or Screener to personalize this feed — or quick-add:</span>
        <div class="wf-qadd">${QUICK_ADD.map((s) => `<button type="button" class="wf-pill" data-wf-qadd="${esc(s)}">+ ${esc(s)}</button>`).join('')}</div>
      </div>` : ''}

      <div class="wf-controls">
        <div class="wf-tags" role="group" aria-label="Filter updates by tag">
          ${FEED_TAGS.map((t) => `<button type="button" class="wf-tag" data-wf-tag="${esc(t)}" aria-pressed="${t === state.tag}">${esc(t)}</button>`).join('')}
        </div>
        <div class="wf-right-ctrls">
          <input type="search" id="wf-search" placeholder="Filter headlines or tickers…" aria-label="Filter feed updates">
          <button type="button" class="wf-noise-btn" id="wf-noise" aria-pressed="false">Routine hidden</button>
        </div>
      </div>

      <div id="wf-list" class="wf-list"><div class="wf-empty" role="status">Loading signal feed…</div></div>
      <div class="wf-foot" id="wf-foot" hidden>
        <span id="wf-count"></span>
        <button type="button" class="wf-btn" id="wf-more">Load more updates</button>
      </div>
    </div>
  `;

  const q = (s) => host.querySelector(s);
  const qq = (s) => [...host.querySelectorAll(s)];
  let seq = 0;
  let tm;

  async function loadFeed() {
    const reqId = ++seq;
    const curSyms = watched();
    const usingWatch = state.mode === 'watchlist' && curSyms.length > 0;
    if (state.mode === 'watchlist' && !curSyms.length) {
      q('#wf-sub').textContent = 'Save at least one company below (or click a ticker above) to filter updates to your watchlist.';
      q('#wf-list').innerHTML = `<div class="wf-empty">
        <p>Your watchlist is empty. Switch to <b>Market Signal Feed</b> or quick-add a stock above to see live updates.</p>
        <button type="button" class="wf-btn" id="wf-switch-market">View Market Signal Feed</button>
      </div>`;
      q('#wf-switch-market').onclick = () => {
        state.mode = 'market';
        syncButtons();
        loadFeed();
      };
      q('#wf-foot').hidden = true;
      return;
    }

    const qs = new URLSearchParams();
    if (usingWatch) qs.set('symbols', curSyms.join(','));
    if (state.tag && state.tag !== 'All') qs.set('tag', state.tag);
    if (state.q.trim()) qs.set('q', state.q.trim());
    if (state.includeNoise) qs.set('include_noise', '1');
    qs.set('limit', String(state.limit));

    try {
      const data = await api(`/api/research/feed?${qs.toString()}`);
      if (reqId !== seq || !host.isConnected) return;

      const hidden = data.hiddenNoise || 0;
      const noiseBtn = q('#wf-noise');
      noiseBtn.setAttribute('aria-pressed', String(state.includeNoise));
      noiseBtn.textContent = state.includeNoise
        ? `Hide routine (${hidden})`
        : `Routine hidden (${hidden})`;

      q('#wf-sub').textContent = usingWatch
        ? `Showing curated disclosures for your ${curSyms.length} watched ${curSyms.length === 1 ? 'company' : 'companies'} · ${hidden} routine procedural filing${hidden === 1 ? '' : 's'} filtered`
        : `Curated high-signal NSE announcements across 527 stocks · ${hidden} routine filing${hidden === 1 ? '' : 's'} filtered`;

      const items = data.items || [];
      if (!items.length) {
        q('#wf-list').innerHTML = `<div class="wf-empty">
          <p>No ${state.includeNoise ? '' : 'high-signal '}updates match these filters.</p>
          ${hidden > 0 && !state.includeNoise ? `<button type="button" class="wf-btn" id="wf-show-noise-empty">Show ${hidden} routine filing${hidden === 1 ? '' : 's'}</button>` : ''}
        </div>`;
        q('#wf-show-noise-empty')?.addEventListener('click', () => {
          state.includeNoise = true;
          loadFeed();
        });
        q('#wf-foot').hidden = true;
        return;
      }

      q('#wf-list').innerHTML = items.map((it) => {
        const sym = it.symbol || '';
        const tone = tagTone(it);
        const isNews = it.sourceType === 'news';
        return `<article class="wf-card${it.isNoise ? ' is-noise' : ''}">
          <div class="wf-card-top">
            <div class="wf-card-id">
              ${sym ? `<a class="wf-sym" href="/companies/${encodeURIComponent(sym)}">${esc(sym)}</a>` : ''}
              ${it.name ? `<span class="wf-co">${esc(it.name)}</span>` : ''}
              <span class="pill ${tone}">${esc(it.tag || it.category || 'Filing')}</span>
              <span class="wf-src">${esc(it.publisher || (isNews ? 'Market News' : 'NSE Filing'))}</span>
            </div>
            <time class="mono">${esc(it.date || '')}</time>
          </div>
          <h3>${esc(it.headline || it.category || '')}</h3>
          <p>${esc(it.summary || '')}</p>
          <div class="wf-card-foot">
            <span>${esc(it.sector || it.category || '')}</span>
            <a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">${isNews ? 'Read article ↗' : 'Open filing PDF ↗'}</a>
          </div>
        </article>`;
      }).join('');

      q('#wf-count').textContent = `Showing ${items.length} of ${data.matched} updates`;
      q('#wf-more').hidden = items.length >= data.matched;
      q('#wf-foot').hidden = false;
    } catch (err) {
      if (reqId !== seq) return;
      q('#wf-list').innerHTML = `<div class="wf-empty"><p>${esc(err.message || 'Unable to load signal feed.')}</p></div>`;
      q('#wf-foot').hidden = true;
    }
  }

  function syncButtons() {
    qq('[data-wf-mode]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.wfMode === state.mode)));
    qq('[data-wf-tag]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.wfTag === state.tag)));
  }

  qq('[data-wf-mode]').forEach((b) => {
    b.onclick = () => {
      state.mode = b.dataset.wfMode;
      state.limit = 24;
      syncButtons();
      loadFeed();
    };
  });

  qq('[data-wf-tag]').forEach((b) => {
    b.onclick = () => {
      state.tag = b.dataset.wfTag;
      state.limit = 24;
      syncButtons();
      loadFeed();
    };
  });

  qq('[data-wf-qadd]').forEach((b) => {
    b.onclick = () => onQuickAdd?.(b.dataset.wfQadd);
  });

  q('#wf-search').oninput = (e) => {
    clearTimeout(tm);
    state.q = e.target.value;
    state.limit = 24;
    tm = setTimeout(loadFeed, 140);
  };

  q('#wf-noise').onclick = () => {
    state.includeNoise = !state.includeNoise;
    loadFeed();
  };

  q('#wf-more').onclick = () => {
    state.limit += 24;
    loadFeed();
  };

  syncButtons();
  await loadFeed();
}
