const hub = document.getElementById('account-hub');
if (hub) {
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const cfg = await (window.__arthaConfigPromise ||= fetch('/api/site/config').then(r => r.ok ? r.json() : null).catch(() => null));
  const isGoogle = hub.dataset.google === '1';

  const post = async (route, data) => {
    const r = await fetch(`/api/site/${route}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': cfg?.csrf || '' },
      body: JSON.stringify(data),
    });
    const res = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(res.error || 'Request failed.');
    return res;
  };

  const setMsg = (el, text, isErr = false) => {
    if (!el) return;
    el.classList.toggle('is-error', isErr);
    el.textContent = text;
  };

  const copyText = async (text, btn) => {
    const prev = btn.textContent;
    try { await navigator.clipboard.writeText(text); btn.textContent = 'Copied'; }
    catch { btn.textContent = 'Copy manually'; }
    setTimeout(() => { btn.textContent = prev; }, 1800);
  };

  // Sidebar tab switching synced with URL hash
  const tabs = [...hub.querySelectorAll('[data-ah-tab]')];
  const panes = [...hub.querySelectorAll('[data-ah-pane]')];
  const validTabs = new Set(tabs.map(t => t.dataset.ahTab));
  const activate = key => {
    const target = validTabs.has(key) ? key : 'profile';
    tabs.forEach(t => t.setAttribute('aria-selected', String(t.dataset.ahTab === target)));
    panes.forEach(p => { p.hidden = p.dataset.ahPane !== target; });
    if (location.hash.slice(1) !== target) history.replaceState(null, '', location.pathname + '#' + target);
  };
  tabs.forEach(t => t.addEventListener('click', () => activate(t.dataset.ahTab)));
  window.addEventListener('hashchange', () => activate(location.hash.slice(1)));
  activate(location.hash.slice(1));

  // Sync avatar & identity across sidebar, preview, and top-right navbar button
  const updateAvatarUI = (avatar, name, nickname, email) => {
    const initials = (name || email || 'A').trim().split(/\s+/).slice(0, 2).map(s => s[0]?.toUpperCase() || '').join('') || 'A';
    const html = avatar
      ? `<img src="${esc(avatar)}" alt="" class="ah-avatar__img" referrerpolicy="no-referrer">`
      : `<span class="ah-avatar__init">${esc(initials)}</span>`;
    ['ah-sidebar-avatar', 'ah-photo-preview'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.innerHTML = html;
    });
    document.querySelectorAll('.ar-profile-btn').forEach(btn => {
      btn.innerHTML = avatar ? `<img src="${esc(avatar)}" alt="" referrerpolicy="no-referrer">` : `<span aria-hidden="true">${esc(initials)}</span>`;
    });
    const sName = document.getElementById('ah-sidebar-name');
    const sSub = document.getElementById('ah-sidebar-sub');
    if (sName && name) sName.textContent = name;
    if (sSub && email != null) sSub.textContent = (nickname ? `@${nickname} · ` : '') + email;
    document.querySelectorAll('.ar-profile-head strong').forEach(el => {
      el.textContent = nickname ? `@${nickname}` : (name || email || 'Account');
    });
    if (email != null) document.querySelectorAll('.ar-profile-head span').forEach(el => { el.textContent = email; });
  };

  // Profile photo upload (client-side 128x128 square resize to stay tiny in Redis)
  const avatarInput = document.getElementById('ah-avatar-input');
  const profileForm = document.getElementById('ah-profile-form');
  const profileStatus = profileForm?.querySelector('.form-status');
  const resizeAvatar = file => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('Could not read that image.'));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error('Unsupported image file.'));
      img.onload = () => {
        const size = 128;
        const canvas = document.createElement('canvas');
        canvas.width = size; canvas.height = size;
        const ctx = canvas.getContext('2d');
        const side = Math.min(img.width, img.height);
        ctx.drawImage(img, (img.width - side) / 2, (img.height - side) / 2, side, side, 0, 0, size, size);
        resolve(canvas.toDataURL('image/jpeg', 0.82));
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });

  avatarInput?.addEventListener('change', async () => {
    const file = avatarInput.files?.[0];
    if (!file) return;
    setMsg(profileStatus, 'Uploading photo…');
    try {
      const dataUrl = await resizeAvatar(file);
      const res = await post('profile', { avatar: dataUrl });
      updateAvatarUI(res.profile.avatar, res.profile.name, res.profile.nickname, res.profile.email);
      setMsg(profileStatus, 'Profile photo updated.');
    } catch (e) { setMsg(profileStatus, e.message, true); }
    finally { avatarInput.value = ''; }
  });

  document.getElementById('ah-avatar-remove')?.addEventListener('click', async () => {
    setMsg(profileStatus, 'Removing photo…');
    try {
      const res = await post('profile', { avatar: '' });
      updateAvatarUI('', res.profile.name, res.profile.nickname, res.profile.email);
      setMsg(profileStatus, 'Profile photo removed.');
    } catch (e) { setMsg(profileStatus, e.message, true); }
  });

  profileForm?.addEventListener('submit', async e => {
    e.preventDefault();
    const btn = profileForm.querySelector('[type=submit]');
    const name = profileForm.elements.name.value.trim();
    const nickname = profileForm.elements.nickname.value.trim();
    if (!name) return setMsg(profileStatus, 'Display name is required.', true);
    btn.disabled = true; setMsg(profileStatus, 'Saving…');
    try {
      const res = await post('profile', { name, nickname });
      updateAvatarUI(res.profile.avatar, res.profile.name, res.profile.nickname, res.profile.email);
      setMsg(profileStatus, 'Profile saved.');
    } catch (err) { setMsg(profileStatus, err.message, true); }
    finally { btn.disabled = false; }
  });

  // Email change (password accounts)
  const emailForm = document.getElementById('ah-email-form');
  emailForm?.addEventListener('submit', async e => {
    e.preventDefault();
    const btn = emailForm.querySelector('[type=submit]');
    const st = emailForm.querySelector('.form-status');
    btn.disabled = true; setMsg(st, 'Updating email…');
    try {
      const res = await post('email', { email: emailForm.elements.new.value.trim(), password: emailForm.elements.password.value });
      const val = document.getElementById('ah-email-val');
      if (val) val.innerHTML = `${esc(res.email)} <span class="chip chip--pending">Not confirmed</span>`;
      const sSub = document.getElementById('ah-sidebar-sub');
      if (sSub) {
        const nick = profileForm?.elements.nickname.value.trim();
        sSub.textContent = (nick ? `@${nick} · ` : '') + res.email;
      }
      emailForm.reset();
      setMsg(st, 'Email updated. Confirmation required if email delivery is active.');
    } catch (err) { setMsg(st, err.message, true); }
    finally { btn.disabled = false; }
  });

  // --- 2FA rendering ---
  const tfaBadge = document.getElementById('ah-2fa-badge');
  const tfaBody = document.getElementById('ah-2fa-body');
  const tfaStatus = document.getElementById('ah-2fa-status');
  const del2faWrap = document.getElementById('ah-delete-2fa-wrap');

  const renderBackupCodes = codes => {
    const box = document.createElement('div');
    box.className = 'ah-codes-box';
    box.innerHTML = `<div class="ah-row-between"><strong>Recovery backup codes (shown once)</strong><button type="button" class="btn" data-copy-codes>Copy all</button></div>
<div class="ah-codes-grid">${codes.map(c => `<code>${esc(c)}</code>`).join('')}</div>`;
    box.querySelector('[data-copy-codes]').addEventListener('click', e => copyText(codes.join('\n'), e.currentTarget));
    return box;
  };

  const render2fa = (sec, freshCodes = null) => {
    if (del2faWrap) del2faWrap.hidden = !sec.has2fa;
    tfaBadge.textContent = sec.has2fa ? `Enabled · ${sec.backupCount} backup codes` : 'Off';
    tfaBadge.className = 'chip ' + (sec.has2fa ? 'chip--ok' : 'chip--pending');
    tfaBody.innerHTML = '';
    if (freshCodes) tfaBody.appendChild(renderBackupCodes(freshCodes));

    if (!sec.has2fa) {
      tfaBody.innerHTML += `<p class="ah-note">Protect sign-ins with a 6-digit code from Google Authenticator, Authy, 1Password, or Apple Passwords.</p>
<button type="button" class="btn btn--primary" id="ah-2fa-start">Set up 2FA</button>`;
      tfaBody.querySelector('#ah-2fa-start').addEventListener('click', async () => {
        setMsg(tfaStatus, '');
        try {
          const setup = await post('2fa', { action: 'setup' });
          const grouped = setup.secret.replace(/(.{4})/g, '$1 ').trim();
          tfaBody.innerHTML = `<p class="ah-note">Add this key in your authenticator app (Time-based / TOTP, 6 digits, 30s):</p>
<div class="ah-secret-reveal"><code>${esc(grouped)}</code><button type="button" class="btn" id="ah-copy-secret">Copy key</button><button type="button" class="btn" id="ah-copy-uri">Copy URI</button></div>
<form class="ah-inline-form" id="ah-2fa-verify"><input name="code" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="8" placeholder="Enter 6-digit code" required><button class="btn btn--primary" type="submit">Enable 2FA</button></form>`;
          tfaBody.querySelector('#ah-copy-secret').addEventListener('click', e => copyText(setup.secret, e.currentTarget));
          tfaBody.querySelector('#ah-copy-uri').addEventListener('click', e => copyText(setup.uri, e.currentTarget));
          tfaBody.querySelector('#ah-2fa-verify').addEventListener('submit', async ev => {
            ev.preventDefault();
            const code = ev.currentTarget.elements.code.value.trim();
            setMsg(tfaStatus, 'Verifying…');
            try {
              const res = await post('2fa', { action: 'enable', code });
              setMsg(tfaStatus, 'Two-factor authentication enabled. Save your recovery codes now.');
              render2fa({ has2fa: true, backupCount: res.backupCount, isGoogle }, res.backupCodes);
            } catch (err) { setMsg(tfaStatus, err.message, true); }
          });
        } catch (err) { setMsg(tfaStatus, err.message, true); }
      });
    } else {
      const pwInput = isGoogle ? '' : '<input name="password" type="password" autocomplete="current-password" placeholder="Current password" required>';
      const wrap = document.createElement('div');
      wrap.className = 'ah-2fa-controls';
      wrap.innerHTML = `<form class="ah-inline-form" id="ah-2fa-regen"><input name="code" type="text" inputmode="numeric" maxlength="8" placeholder="6-digit TOTP code" required><button class="btn" type="submit">Regenerate backup codes</button></form>
<form class="ah-inline-form" id="ah-2fa-disable">${pwInput}<input name="code" type="text" maxlength="12" placeholder="6-digit or backup code" required><button class="btn btn--danger" type="submit">Disable 2FA</button></form>`;
      tfaBody.appendChild(wrap);
      wrap.querySelector('#ah-2fa-regen').addEventListener('submit', async ev => {
        ev.preventDefault();
        setMsg(tfaStatus, '');
        try {
          const res = await post('2fa', { action: 'regen_codes', code: ev.currentTarget.elements.code.value.trim() });
          setMsg(tfaStatus, 'New recovery backup codes generated.');
          render2fa({ has2fa: true, backupCount: res.backupCount, isGoogle }, res.backupCodes);
        } catch (err) { setMsg(tfaStatus, err.message, true); }
      });
      wrap.querySelector('#ah-2fa-disable').addEventListener('submit', async ev => {
        ev.preventDefault();
        if (!confirm('Disable two-factor authentication on this account?')) return;
        const f = ev.currentTarget;
        setMsg(tfaStatus, '');
        try {
          await post('2fa', { action: 'disable', code: f.elements.code.value.trim(), password: f.elements.password?.value || '' });
          setMsg(tfaStatus, 'Two-factor authentication disabled.');
          render2fa({ has2fa: false, backupCount: 0, isGoogle });
        } catch (err) { setMsg(tfaStatus, err.message, true); }
      });
    }
  };

  // --- Devices ---
  const devList = document.getElementById('ah-devices-list');
  const devStatus = document.getElementById('ah-devices-status');
  const renderDevices = sessions => {
    if (!sessions.length) { devList.innerHTML = '<p class="ah-note">No active sessions found.</p>'; return; }
    devList.innerHTML = sessions.map(s => `<div class="ah-device-row">
<div><strong>${esc(s.device)}</strong> ${s.current ? '<span class="chip chip--ok">This device</span>' : ''}
<div class="ah-muted measured">${esc(s.ip || 'Unknown IP')}${s.created ? ` · Signed in ${esc(s.created.replace('T', ' ').replace('+00:00', ' UTC'))}` : ''}</div></div>
${s.current ? '' : `<button type="button" class="btn btn--danger" data-revoke-sess="${esc(s.id)}">Revoke</button>`}
</div>`).join('');
  };
  devList?.addEventListener('click', async e => {
    const btn = e.target.closest('[data-revoke-sess]');
    if (!btn) return;
    btn.disabled = true; setMsg(devStatus, '');
    try {
      const res = await post('sessions', { action: 'revoke', id: btn.dataset.revokeSess });
      renderDevices(res.sessions);
      setMsg(devStatus, 'Device session revoked.');
    } catch (err) { setMsg(devStatus, err.message, true); btn.disabled = false; }
  });
  document.getElementById('ah-revoke-others')?.addEventListener('click', async () => {
    setMsg(devStatus, '');
    try {
      const res = await post('sessions', { action: 'revoke_others' });
      renderDevices(res.sessions);
      setMsg(devStatus, 'Signed out all other devices.');
    } catch (err) { setMsg(devStatus, err.message, true); }
  });

  // --- API Keys ---
  const keysTbody = document.getElementById('ah-keys-tbody');
  const keysStatus = document.getElementById('ah-keys-status');
  const keysReveal = document.getElementById('ah-key-reveal');
  const keysVal = document.getElementById('ah-key-val');
  const keyForm = document.getElementById('ah-key-create');
  const renderKeys = payload => {
    const keys = payload.keys || [], max = Number(payload.maxKeys || 3);
    const planEl = document.getElementById('ah-keys-plan');
    if (planEl && payload.plan) planEl.textContent = `${payload.plan.name} · ${Number(payload.limit).toLocaleString('en-IN')} req/day`;
    const slots = document.getElementById('ah-keys-slots');
    if (slots) slots.textContent = `${Math.max(0, max - keys.length)} of ${max} slots remaining`;
    const usageH = document.getElementById('ah-keys-usage-h');
    if (usageH && payload.limit != null) usageH.textContent = `Used Today / ${payload.limit}`;
    if (keyForm) keyForm.querySelector('button').disabled = keys.length >= max;
    keysTbody.innerHTML = keys.map(k => `<tr><td>${esc(k.label)}</td><td><code>${esc(k.prefix)}</code></td><td class="measured">${esc(k.created)}</td><td class="measured">${esc(k.usedToday)}</td><td><button type="button" class="btn btn--danger" data-revoke-key="${esc(k.id)}">Revoke</button></td></tr>`).join('')
      || '<tr><td colspan="5" class="ah-muted">No active API keys.</td></tr>';
  };
  document.getElementById('ah-key-copy')?.addEventListener('click', e => copyText(keysVal.textContent, e.currentTarget));
  keyForm?.addEventListener('submit', async e => {
    e.preventDefault();
    const btn = keyForm.querySelector('button');
    btn.disabled = true; setMsg(keysStatus, '');
    try {
      const res = await post('api-keys', { action: 'create', label: keyForm.elements.label.value.trim() || 'Default' });
      if (res.key) { keysVal.textContent = res.key; keysReveal.hidden = false; keyForm.reset(); }
      renderKeys(res);
    } catch (err) { setMsg(keysStatus, err.message, true); }
    finally { btn.disabled = false; }
  });
  keysTbody?.addEventListener('click', async e => {
    const btn = e.target.closest('[data-revoke-key]');
    if (!btn || !confirm('Revoke this API key immediately?')) return;
    btn.disabled = true; setMsg(keysStatus, '');
    try {
      const res = await post('api-keys', { action: 'revoke', id: btn.dataset.revokeKey });
      renderKeys(res);
      setMsg(keysStatus, 'API key revoked.');
    } catch (err) { setMsg(keysStatus, err.message, true); btn.disabled = false; }
  });

  // --- Usage ---
  const renderUsage = u => {
    const pct = (a, b) => Math.min(100, b ? Math.round((a / b) * 100) : 0);
    document.getElementById('ah-usage-metrics').innerHTML = `
      <div class="ah-metric"><span class="ah-muted">REST API today</span><strong class="measured">${u.apiUsedToday.toLocaleString('en-IN')} / ${u.apiLimit.toLocaleString('en-IN')}</strong><div class="ah-progress"><i style="width:${pct(u.apiUsedToday, u.apiLimit)}%"></i></div></div>
      <div class="ah-metric"><span class="ah-muted">Excel exports today</span><strong class="measured">${u.exportUsedToday.toLocaleString('en-IN')} / ${u.exportLimit.toLocaleString('en-IN')}</strong><div class="ah-progress"><i style="width:${pct(u.exportUsedToday, u.exportLimit)}%"></i></div></div>
      <div class="ah-metric"><span class="ah-muted">Overage credits</span><strong class="measured">${u.creditsBalance.toLocaleString('en-IN')} left</strong><span class="ah-muted measured">${u.overageToday.toLocaleString('en-IN')} used today</span></div>`;
    const maxReq = Math.max(1, ...u.history7d.map(d => d.requests));
    document.getElementById('ah-usage-bars').innerHTML = u.history7d.map(d => {
      const h = Math.max(4, Math.round((d.requests / maxReq) * 100));
      return `<div class="ah-bar-col"><span class="measured">${d.requests}</span><div class="ah-bar-track"><i style="height:${h}%"></i></div><span class="ah-muted measured">${esc(d.date.slice(5))}</span></div>`;
    }).join('');
  };

  // --- Billing & Credits ---
  const billingStatus = document.getElementById('ah-billing-status');
  const renderBilling = b => {
    const chip = document.getElementById('ah-plan-chip');
    if (chip) chip.textContent = `${b.plan.name} · ₹${b.plan.price_inr_monthly.toLocaleString('en-IN')}/mo`;
    document.getElementById('ah-plan-grid').innerHTML = b.plans.map(p => {
      const active = p.id === b.plan.id;
      const action = active ? '<span class="chip chip--ok">Current plan</span>'
        : p.id === 'free' ? ''
        : `<button type="button" class="btn ${p.id === 'pro' ? 'btn--primary' : ''}" data-upgrade-plan="${esc(p.id)}">Request ${esc(p.name)}</button>`;
      return `<div class="ah-plan-card${active ? ' is-active' : ''}">
        <div class="ah-row-between"><strong>${esc(p.name)}</strong><span class="measured">₹${p.price_inr_monthly.toLocaleString('en-IN')}/mo</span></div>
        <div class="ah-muted measured">${p.api_daily_limit.toLocaleString('en-IN')} API req/day · ${p.export_daily_limit} Excel/day · ${p.max_keys} keys${p.mcp_access ? ' · MCP' : ''}</div>
        ${action}
      </div>`;
    }).join('');

    document.getElementById('ah-credit-balance').textContent = `${b.credits.balance.toLocaleString('en-IN')} credits`;
    document.getElementById('ah-pack-grid').innerHTML = b.packs.map(pk => `<div class="ah-pack-card">
      <strong>${esc(pk.label)}</strong>
      <span class="measured">₹${pk.price_inr.toLocaleString('en-IN')}</span>
      <button type="button" class="btn" data-buy-pack="${esc(pk.id)}">Add credits</button>
    </div>`).join('');

    const ledger = document.getElementById('ah-credit-ledger');
    ledger.innerHTML = b.credits.history?.length
      ? `<div class="table-wrap"><table class="ah-table"><thead><tr><th>Date</th><th>Reason</th><th>Change</th><th>Balance</th></tr></thead><tbody>${b.credits.history.map(h => `<tr><td class="measured">${esc((h.date || '').slice(0, 10))}</td><td>${esc(h.reason)}</td><td class="measured">${h.delta > 0 ? '+' : ''}${h.delta}</td><td class="measured">${h.balance}</td></tr>`).join('')}</tbody></table></div>`
      : '';
  };

  hub.addEventListener('click', async e => {
    const up = e.target.closest('[data-upgrade-plan]');
    if (up) {
      up.disabled = true; setMsg(billingStatus, 'Submitting request…');
      try {
        const res = await post('billing', { action: 'upgrade', plan: up.dataset.upgradePlan });
        setMsg(billingStatus, res.message);
      } catch (err) { setMsg(billingStatus, err.message, true); }
      finally { up.disabled = false; }
      return;
    }
    const pk = e.target.closest('[data-buy-pack]');
    if (pk) {
      pk.disabled = true; setMsg(billingStatus, 'Submitting credit request…');
      try {
        const res = await post('billing', { action: 'credits', pack: pk.dataset.buyPack });
        setMsg(billingStatus, res.message);
      } catch (err) { setMsg(billingStatus, err.message, true); }
      finally { pk.disabled = false; }
    }
  });

  // --- Connectors ---
  const renderConnectors = c => {
    const mcpSnippet = `curl -H "Authorization: Bearer $ARTHA_API_KEY" "${c.apiEndpoint}/companies/HDFCBANK"`;
    document.getElementById('ah-conn-grid').innerHTML = `
      <div class="ah-card"><div class="ah-row-between"><strong>Watchlist &amp; Alerts Sync</strong><span class="chip chip--ok">Active</span></div>
        <p class="ah-note measured">${c.watchlistCount} tracked stocks · ${c.alertCount} alert rules</p>
        <a class="btn" href="/watchlist">Open Watchlist &amp; Alerts</a></div>
      <div class="ah-card"><div class="ah-row-between"><strong>Google Sign-In</strong><span class="chip ${c.isGoogle ? 'chip--ok' : ''}">${c.isGoogle ? 'Connected' : 'Email & password'}</span></div>
        <p class="ah-note">${c.isGoogle ? 'Authenticated via Google Identity Services.' : 'Signed in with salted scrypt password credentials.'}</p></div>
      <div class="ah-card"><div class="ah-row-between"><strong>REST API &amp; MCP Connector</strong><span class="chip ${c.mcpAccess ? 'chip--ok' : ''}">${c.mcpAccess ? 'Ultra MCP Ready' : 'REST API Active'}</span></div>
        <div class="ah-secret-reveal"><code>${esc(mcpSnippet)}</code><button type="button" class="btn" id="ah-copy-conn">Copy</button></div>
        <a class="btn" href="/api-docs">API documentation</a></div>
      <div class="ah-card"><div class="ah-row-between"><strong>Excel (.xlsx) Export</strong><span class="chip chip--ok">Active</span></div>
        <p class="ah-note">Multi-sheet financial models directly from company pages and screener.</p>
        <a class="btn" href="/screener">Open Screener</a></div>`;
    document.getElementById('ah-copy-conn')?.addEventListener('click', e => copyText(mcpSnippet, e.currentTarget));
  };

  // Initial data load
  try {
    const [acctRes, keyRes] = await Promise.all([
      fetch('/api/site/account-data').then(r => r.ok ? r.json() : null),
      fetch('/api/site/api-keys').then(r => r.ok ? r.json() : null),
    ]);
    if (acctRes?.ok) {
      render2fa(acctRes.security);
      renderDevices(acctRes.sessions);
      renderUsage(acctRes.usage);
      renderBilling(acctRes.billing);
      renderConnectors(acctRes.connectors);
    }
    if (keyRes?.ok) renderKeys(keyRes);
  } catch {
    setMsg(tfaStatus, 'Could not load account details. Refresh to retry.', true);
  }
}
