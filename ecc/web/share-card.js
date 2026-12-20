// Client-side branded 1200x630 Valuation Share Card PNG generator (lazy-loaded on click).

const fmtInr = (v) => (Number.isFinite(v) ? `₹${Math.round(v).toLocaleString('en-IN')}` : '—');
const fmtDec = (v) => (Number.isFinite(v) ? `₹${v.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—');
const fmtCr = (v) => (Number.isFinite(v) ? `₹${Math.round(v).toLocaleString('en-IN')} Cr` : '—');

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
  ctx.closePath();
}

export async function exportShareCard(company, model, fixedVal, quality) {
  const W = 1200, H = 630;
  const canvas = document.createElement('canvas');
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Canvas unavailable');

  const bg = ctx.createLinearGradient(0, 0, W, H);
  bg.addColorStop(0, '#0a1628');
  bg.addColorStop(1, '#122742');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, W, H);

  // Top teal bar
  ctx.fillStyle = '#0d9488';
  ctx.fillRect(0, 0, W, 6);

  // Header brand + date
  ctx.fillStyle = '#f8fafc';
  ctx.font = '700 32px Inter, system-ui, sans-serif';
  ctx.fillText('Artha', 56, 66);
  const wBrand = ctx.measureText('Artha').width;
  ctx.fillStyle = '#2dd4bf';
  ctx.fillText('.', 56 + wBrand, 66);

  const last = company.bars?.at(-1);
  const prev = company.bars?.at(-2);
  const close = last?.[4] ?? model?.profile?.price;
  const chg = last && prev?.[4] > 0 ? ((last[4] - prev[4]) / prev[4]) * 100 : null;
  const asOf = company.priceDate || (last?.[0] ? new Date(last[0] * 1000).toISOString().slice(0, 10) : 'Latest snapshot');

  ctx.fillStyle = '#94a3b8';
  ctx.font = '600 15px ui-monospace, monospace';
  ctx.textAlign = 'right';
  ctx.fillText(`NSE:${company.symbol} · ${asOf}`, W - 56, 62);
  ctx.textAlign = 'left';

  // Company Title + Sector
  ctx.fillStyle = '#ffffff';
  ctx.font = '700 42px Inter, system-ui, sans-serif';
  const title = (company.name || company.symbol).slice(0, 38);
  ctx.fillText(title, 56, 134);
  ctx.fillStyle = '#94a3b8';
  ctx.font = '500 20px Inter, system-ui, sans-serif';
  ctx.fillText(`${company.sector || ''} · ${String(company.subtype || '').replaceAll('_', ' ')}`, 56, 170);

  // Three KPI cards
  const cardY = 212, cardH = 228, gap = 22, cardW = (W - 112 - gap * 2) / 3;
  const drawCard = (x, label, mainText, subText, badge = null) => {
    ctx.fillStyle = 'rgba(255,255,255,0.06)';
    roundRect(ctx, x, cardY, cardW, cardH, 18);
    ctx.fill();
    ctx.strokeStyle = 'rgba(148,163,184,0.22)';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    ctx.fillStyle = '#94a3b8';
    ctx.font = '700 14px Inter, system-ui, sans-serif';
    ctx.fillText(label, x + 26, cardY + 42);

    ctx.fillStyle = '#f8fafc';
    ctx.font = '700 44px ui-monospace, monospace';
    ctx.fillText(mainText, x + 26, cardY + 112);

    if (badge) {
      ctx.fillStyle = badge.bg;
      roundRect(ctx, x + 26, cardY + 132, badge.w || 210, 34, 999);
      ctx.fill();
      ctx.fillStyle = badge.fg;
      ctx.font = '700 15px Inter, system-ui, sans-serif';
      ctx.fillText(badge.text, x + 40, cardY + 154);
    }

    ctx.fillStyle = '#cbd5e1';
    ctx.font = '500 15px Inter, system-ui, sans-serif';
    ctx.fillText(subText.slice(0, 38), x + 26, cardY + 200);
  };

  drawCard(
    56,
    'NSE CLOSE PRICE',
    fmtDec(close),
    `52W Range: ${fmtInr(model?.profile?.low52)} – ${fmtInr(model?.profile?.high52)}`,
    chg !== null ? {
      text: `${chg >= 0 ? '+' : ''}${chg.toFixed(2)}% 1D`,
      bg: chg >= 0 ? 'rgba(16,185,129,0.2)' : 'rgba(239,68,68,0.2)',
      fg: chg >= 0 ? '#34d399' : '#f87171',
      w: 132,
    } : null,
  );

  const fv = fixedVal?.blended;
  const up = fixedVal?.upsidePct;
  const upBadge = Number.isFinite(up) ? {
    text: up >= 10 ? `UNDERVALUED +${Math.round(up)}%` : up <= -10 ? `OVERVALUED ${Math.round(up)}%` : `NEAR FAIR VALUE (${up >= 0 ? '+' : ''}${Math.round(up)}%)`,
    bg: up >= 10 ? 'rgba(16,185,129,0.22)' : up <= -10 ? 'rgba(239,68,68,0.22)' : 'rgba(245,158,11,0.22)',
    fg: up >= 10 ? '#34d399' : up <= -10 ? '#f87171' : '#fbbf24',
    w: 256,
  } : { text: 'ARCHETYPE COVERAGE', bg: 'rgba(45,212,191,0.18)', fg: '#2dd4bf', w: 205 };

  drawCard(
    56 + cardW + gap,
    'ARTHA FAIR VALUE',
    Number.isFinite(fv) ? fmtInr(fv) : 'Core Snapshot',
    model?.methodLabel || 'Automated Indian Equity Research',
    upBadge,
  );

  const mcap = model?.profile?.marketCapCr ?? company.liveFundamentals?.marketCapCr;
  const pe = model?.profile?.pe ?? company.liveFundamentals?.trailingPe;
  const roe = model?.profile?.roe ?? company.liveFundamentals?.roePct;
  drawCard(
    56 + (cardW + gap) * 2,
    'QUALITY & FUNDAMENTALS',
    Number.isFinite(quality?.qualityPct) ? `${quality.qualityPct}/100` : 'N/A',
    `MCap ${fmtCr(mcap)} · P/E ${Number.isFinite(pe) ? pe.toFixed(1) + 'x' : '—'}`,
    {
      text: `Prof ${quality?.profPct ?? '—'} · Solv ${quality?.solvPct ?? '—'} · ROE ${Number.isFinite(roe) ? roe.toFixed(1) + '%' : '—'}`,
      bg: 'rgba(56,189,248,0.18)',
      fg: '#7dd3fc',
      w: 280,
    },
  );

  // Footer strip
  ctx.fillStyle = 'rgba(255,255,255,0.08)';
  ctx.fillRect(56, 488, W - 112, 1);
  ctx.fillStyle = '#94a3b8';
  ctx.font = '500 15px Inter, system-ui, sans-serif';
  ctx.fillText('Educational equity research snapshot · Not investment advice', 56, 540);
  ctx.fillStyle = '#2dd4bf';
  ctx.font = '600 17px ui-monospace, monospace';
  ctx.textAlign = 'right';
  const host = (typeof location !== 'undefined' && location.host) ? location.host : 'arthaa.xyz';
  ctx.fillText(`${host}/companies/${company.symbol}`, W - 56, 540);
  ctx.textAlign = 'left';

  const blob = await new Promise((res) => canvas.toBlob(res, 'image/png'));
  if (!blob) throw new Error('Could not encode PNG');
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${company.symbol}-artha-card.png`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);

  let copied = false;
  try {
    if (navigator.clipboard?.write && typeof ClipboardItem !== 'undefined') {
      await Promise.race([
        navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]).then(() => { copied = true; }),
        new Promise((r) => setTimeout(r, 350)),
      ]);
    }
  } catch {}
  return { downloaded: true, copied };
}
