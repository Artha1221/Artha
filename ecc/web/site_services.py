"""Accounts, sessions and contact delivery.

Accounts live in Upstash Redis (KV_REST_API_URL / KV_REST_API_TOKEN):
  user:<uid>        JSON {name, email, created, verified, password?}  uid is e:<email> or g:<google sub>
  plan:<uid>        JSON {plan, updated} or a plan id, defaults to free
  sess:<sha256>     uid, expires with the session; the cookie holds the token, never account data
  sessions:<uid>    set of that user's session hashes, so sign-out-everywhere and deletion revoke them
  reset:<sha256>    uid, a single-use password reset link for 30 minutes
  verify:<sha256>   uid, a single-use email confirmation link for 24 hours
  rl:<key>          attempt counters for rate limits
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import ssl
from email.message import EmailMessage
from html import escape
from urllib.request import Request, urlopen

from site_pages import simple, site_url
import alerts_engine

SESSION_AGE = 604800
SUPPORT_EMAIL = 'cloveapi12@gmail.com'
EMAIL = re.compile(r'[^\s@\r\n]+@[^\s@\r\n]+\.[^\s@\r\n]+')
BETA_USECASES = (
    'AI Agent / MCP Integration',
    'Excel / Spreadsheet Add-in',
    'Public Research REST API',
    'Investor / Mentor Feedback',
    'Other',
)
FEEDBACK_TOPICS = (
    'Website UX / Bug', 'API / Developer Docs', 'Excel Export',
    'Company Data Issue', 'Feature Request', 'Investor / Mentor Note',
)


def redis(*commands):
    """Run Redis commands in one Upstash pipeline and return each result."""
    request = Request(os.environ['KV_REST_API_URL'].rstrip('/') + '/pipeline', json.dumps(commands).encode(),
                      {'Authorization': 'Bearer ' + os.environ['KV_REST_API_TOKEN'], 'Content-Type': 'application/json'})
    with urlopen(request, timeout=5) as response:
        results = json.loads(response.read())
    for item in results:
        if 'error' in item:
            raise RuntimeError(item['error'])
    return [item['result'] for item in results]


def accounts_ready():
    return bool(os.environ.get('KV_REST_API_URL') and os.environ.get('KV_REST_API_TOKEN'))


def auth_ready():
    return accounts_ready() and bool(os.environ.get('GOOGLE_CLIENT_ID'))


def contact_ready():
    return all(os.environ.get(k) for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'CONTACT_TO', 'CONTACT_FROM'))


def send_mail(to, subject, text, reply_to=None):
    message = EmailMessage()
    message['From'] = os.environ['CONTACT_FROM']
    message['To'] = to
    if reply_to:
        message['Reply-To'] = reply_to
    message['Subject'] = subject
    message.set_content(text)
    with smtplib.SMTP_SSL(os.environ['SMTP_HOST'], int(os.environ.get('SMTP_PORT', '465')), context=ssl.create_default_context(), timeout=15) as smtp:
        smtp.login(os.environ['SMTP_USER'], os.environ['SMTP_PASSWORD'])
        smtp.send_message(message)


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    return 'scrypt$' + salt.hex() + '$' + hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1).hex()


def check_password(password, stored):
    try:
        _, salt, _ = stored.split('$')
        return hmac.compare_digest(hash_password(password, bytes.fromhex(salt)), stored)
    except (AttributeError, ValueError):
        hash_password(password)  # same cost when there is no account, so timing does not reveal which emails exist
        return False


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def allowed(key, limit, window):
    count, _ = redis(['INCR', 'rl:' + key], ['EXPIRE', 'rl:' + key, window, 'NX'])
    return count <= limit


def read_cookie(header, name):
    # Not SimpleCookie: it stops at the first value it cannot parse (Google's g_state cookie is JSON) and drops the rest.
    for part in (header or '').split(';'):
        key, _, value = part.strip().partition('=')
        if key == name:
            return value
    return ''


def get_user(uid):
    raw = redis(['GET', 'user:' + uid])[0]
    return json.loads(raw) if raw else None


def start_session(uid):
    token = secrets.token_urlsafe(32)
    redis(['SET', 'sess:' + digest(token), uid, 'EX', SESSION_AGE], ['SADD', 'sessions:' + uid, digest(token)],
          ['EXPIRE', 'sessions:' + uid, SESSION_AGE])
    return token


def session_user(token):
    """(uid, user) for a live session token, else None; fails closed if the store is unreachable."""
    if not token or not accounts_ready():
        return None
    try:
        uid = redis(['GET', 'sess:' + digest(token)])[0]
        user = uid and get_user(uid)
        return (uid, user) if user else None
    except Exception:
        return None


def end_session(uid, token):
    redis(['DEL', 'sess:' + digest(token)], ['SREM', 'sessions:' + uid, digest(token)])


def end_sessions(uid, keep=''):
    hashes = [h for h in redis(['SMEMBERS', 'sessions:' + uid])[0] if h != (keep and digest(keep))]
    if hashes:
        redis(['DEL', *('sess:' + h for h in hashes)], ['SREM', 'sessions:' + uid, *hashes])


def get_watchlist(uid):
    raw = redis(['GET', 'watchlist:' + uid])[0]
    if not raw:
        return []
    try:
        return alerts_engine.normalize_symbols(json.loads(raw))
    except Exception:
        return []


def set_watchlist(uid, symbols):
    clean = alerts_engine.normalize_symbols(symbols)
    redis(['SET', 'watchlist:' + uid, json.dumps(clean)])
    return clean


def get_alerts(uid):
    raw = redis(['GET', 'alerts:' + uid])[0]
    if not raw:
        return {'emailDigest': False, 'rules': [], 'lastSentDate': ''}
    try:
        data = json.loads(raw)
        return {
            'emailDigest': bool(data.get('emailDigest')),
            'rules': list(data.get('rules') or [])[:alerts_engine.MAX_RULES],
            'lastSentDate': str(data.get('lastSentDate') or ''),
        }
    except Exception:
        return {'emailDigest': False, 'rules': [], 'lastSentDate': ''}


def set_alerts(uid, data):
    payload = {
        'emailDigest': bool(data.get('emailDigest')),
        'rules': list(data.get('rules') or [])[:alerts_engine.MAX_RULES],
        'lastSentDate': str(data.get('lastSentDate') or ''),
    }
    cmds = [['SET', 'alerts:' + uid, json.dumps(payload)]]
    cmds.append(['SADD' if payload['emailDigest'] else 'SREM', 'alert_subscribers', uid])
    redis(*cmds)
    return payload


def delete_user_data(uid):
    import api_keys
    api_keys.revoke_all_keys(uid)
    redis(['DEL', 'user:' + uid, 'sessions:' + uid, 'watchlist:' + uid, 'alerts:' + uid, 'plan:' + uid],
          ['SREM', 'alert_subscribers', uid])


def send_verification(uid, user):
    """Email a 24-hour confirmation link; returns False while email delivery is not configured."""
    if not contact_ready():
        return False
    link = secrets.token_urlsafe(32)
    redis(['SET', 'verify:' + digest(link), uid, 'EX', 86400])
    send_mail(user['email'], 'Confirm your Artha email', f"Welcome to Artha, {user.get('name') or 'there'}.\n\nConfirm this is your email address within 24 hours:\n{site_url()}/account/verify?token={link}\n\nIf you did not create an Artha account, ignore this email.")
    return True


def verify_email(token):
    uid = token and redis(['GETDEL', 'verify:' + digest(token)])[0]
    user = uid and get_user(uid)
    if not user:
        return False
    redis(['SET', 'user:' + uid, json.dumps({**user, 'verified': True}), 'XX'])
    return True


def valid_password(password):
    return isinstance(password, str) and 10 <= len(password) <= 128


def field(id, label, type='text', autocomplete='', extra='', aside=''):
    reveal = f'<button type="button" class="field__reveal" data-reveal-password aria-controls="{id}" aria-pressed="false">Show</button>' if type == 'password' else ''
    return f'''<div class="field"><div class="field__label"><label for="{id}">{label}</label>{aside}</div><div class="field__control"><input id="{id}" name="{id.split('-')[-1]}" type="{type}" autocomplete="{autocomplete}" required aria-describedby="{id}-help" {extra}>{reveal}</div><p class="field__help" id="{id}-help"></p></div>'''


PASSWORD_RULE = 'minlength="10" maxlength="128"'


def auth_shell(title, lede, body, switch):
    recovery = (
        '<p class="auth-aside__meta">Lost access? <a href="/account/reset">Request a recovery link</a> to reset your password.</p>'
        if accounts_ready() and contact_ready()
        else '<p class="auth-aside__meta">Email recovery is currently offline. All published research remains open without sign-in. <a href="/companies">Browse company research</a>.</p>'
    )
    return f'''<script>(function(){{try{{document.documentElement.dataset.researchTheme=localStorage.getItem('artha-research-theme')==='light'?'light':'dark';}}catch{{document.documentElement.dataset.researchTheme='dark';}}}})()</script><div class="account-workspace"><section class="auth__panel" aria-labelledby="auth-title"><h1 id="auth-title">{title}</h1><p class="auth__lede">{lede}</p><noscript><p class="auth__notice">JavaScript is required to authenticate your session.</p></noscript><p class="form-status" id="account-status" role="status" aria-live="polite"></p>{body}<p class="auth__switch">{switch}</p></section>
<aside class="auth-aside" aria-label="Artha account overview"><div class="auth-brand"><span class="brand-pip" aria-hidden="true"></span><span>Artha</span><span class="auth-brand__tag">Research Workspace</span></div><h2 class="auth-aside__headline">Primary-filing Indian equity research, synchronized across your desk.</h2><ul class="auth-features"><li><strong>Cross-device Watchlist Sync</strong><span>Keep tracked NSE companies synchronized across desktop and mobile sessions.</span></li><li><strong>Price &amp; Fair-Value Buy Zone Alerts</strong><span>Monitor custom price triggers and Artha Fair Value upside thresholds automatically.</span></li><li><strong>Post-Close 3:45 PM IST Filing Digests</strong><span>Receive concise end-of-day summaries of corporate filings and exchange updates.</span></li></ul><div class="auth-aside__foot">{recovery}<p class="auth-aside__meta">Support: <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a></p><p class="auth__legal">Credentials use salted scrypt hashing and HTTP-only session cookies. No public profiles. <a href="/privacy">Privacy policy</a>.</p></div></aside></div>'''


def unavailable():
    return '<p class="auth__notice">Account sign-in is temporarily unavailable while authentication services are configured. All published company research remains open to read without an account.</p>'


def google_block():
    return '<div id="google-signin" class="auth__google"></div><p class="auth__or"><span>or continue with email</span></p>' if auth_ready() else ''


def signin_form():
    if not accounts_ready():
        return unavailable()
    forgot = '<a href="/account/reset">Forgot password?</a>' if contact_ready() else ''
    return google_block() + '<form method="post" class="auth__form" data-route="signin" novalidate>' + field('signin-email', 'Email address', 'email', 'email', 'maxlength="254" autofocus') + field(
        'signin-password', 'Password', 'password', 'current-password', 'maxlength="128"', forgot) + '<button class="btn btn--primary btn--block" type="submit">Sign in</button></form>'


def register_form():
    if not accounts_ready():
        return unavailable()
    return google_block() + '<form method="post" class="auth__form" data-route="register" novalidate>' + field('register-name', 'Full name', 'text', 'name', 'maxlength="100" autofocus') + field(
        'register-email', 'Email address', 'email', 'email', 'maxlength="254"') + field('register-password', 'Password', 'password', 'new-password', PASSWORD_RULE) + '<p class="field__note">Minimum 10 characters. A passphrase is recommended.</p><button class="btn btn--primary btn--block" type="submit">Create account</button></form>'


def dashboard(uid, user):
    import api_keys
    plan = api_keys.get_plan(uid)
    name, email = escape(user.get('name') or 'Not given'), escape(user.get('email', ''))
    google, verified = uid.startswith('g:'), user.get('verified', False)
    confirm_email = '' if verified else ('<form method="post" class="account__confirm" data-route="verify" data-done="Confirmation email sent. Check your inbox." novalidate><p>Confirm your email so you can always recover this account.</p><button class="btn" type="submit">Send confirmation email</button><p class="form-status" role="status" aria-live="polite"></p></form>'
                                         if contact_ready() else '<p class="account__confirm">Email confirmation is being set up. We will ask you to confirm once it is ready.</p>')
    password = '' if google else f'''<section class="account__part" aria-labelledby="password-title"><h2 id="password-title">Password</h2><p>Changing your password signs you out on every other device.</p>
<form method="post" class="auth__form" data-route="password" data-done="Password changed. Other devices are signed out." novalidate>{field('password-current', 'Current password', 'password', 'current-password', 'maxlength="128"')}{field('password-new', 'New password', 'password', 'new-password', PASSWORD_RULE)}<button class="btn" type="submit">Change password</button><p class="form-status" role="status" aria-live="polite"></p></form></section>'''
    confirm = '' if google else field('delete-password', 'Password', 'password', 'current-password', 'maxlength="128"')
    return f'''<script>(function(){{try{{document.documentElement.dataset.researchTheme=localStorage.getItem('artha-research-theme')==='light'?'light':'dark';}}catch{{document.documentElement.dataset.researchTheme='dark';}}}})()</script><div class="account"><header class="account__head"><div><h1>Your account</h1><p>Signed in as {name}.</p></div><button id="logout" class="btn" type="button">Sign out</button></header>
<div class="panels account__panels">
<section class="account__part" aria-labelledby="profile-title"><h2 id="profile-title">Profile</h2><dl class="account__facts"><dt>Name</dt><dd>{name}</dd><dt>Email</dt><dd>{email} <span class="chip chip--{'ok' if verified else 'pending'}">{'Confirmed' if verified else 'Not confirmed'}</span></dd><dt>Sign-in method</dt><dd>{'Google' if google else 'Email and password'}</dd><dt>Member since</dt><dd class="measured">{escape(user.get('created', ''))}</dd></dl>
{confirm_email}<p class="account__private">Only you can see these details. Artha has no public profiles and does not share your email.</p></section>
<section class="account__part" aria-labelledby="sync-title"><h2 id="sync-title">Watchlist &amp; Alerts</h2><p>Your followed NSE stocks and alert rules sync automatically when signed in.</p><a class="btn" href="/watchlist">Open Watchlist &amp; Alerts</a></section>
<section class="account__part" aria-labelledby="api-title"><h2 id="api-title">Developer API Keys</h2><p>{escape(plan['name'])} · {plan['api_daily_limit']:,} req/day</p><a href="/api-docs">Manage keys</a> · <a href="/pricing">Pricing</a></section>
{password}
<section class="account__part" aria-labelledby="devices-title"><h2 id="devices-title">Devices</h2><p>Sign out of Artha everywhere, including this browser, if you used a shared or lost device.</p>
<form method="post" data-route="logout" data-everywhere novalidate><button class="btn" type="submit">Sign out everywhere</button><p class="form-status" role="status" aria-live="polite"></p></form></section>
<section class="account__part account__part--danger" aria-labelledby="delete-title"><h2 id="delete-title">Delete account</h2><p>This permanently erases your name, email and password from Artha and signs you out everywhere. It cannot be undone.</p>
<form method="post" class="auth__form" data-route="delete" novalidate>{field('delete-confirm', 'Type your email to confirm', 'email', 'off', 'maxlength="254"')}{confirm}<button class="btn btn--danger" type="submit">Delete my account</button><p class="form-status" role="status" aria-live="polite"></p></form></section>
</div></div>'''


def account_page(view='', user=None, token=''):
    """view is '' (sign in), 'new' (create account) or 'reset'; user is (uid, user) from session_user."""
    back = '<a href="/account">Back to sign in</a>'
    if view == 'verify':
        try:
            done = accounts_ready() and verify_email(token)
        except Exception:
            done = False
        body = auth_shell('Email confirmed', 'Your email address is verified and recovery is active.', '', '<a href="/account">Return to account</a>') if done else auth_shell(
            'Link expired', 'This verification link is no longer valid. Sign in to request a fresh link.', '', '<a href="/account">Return to account</a>')
        return simple('Confirm email | Artha', 'Confirm your Artha email address.', '/account/verify', body, True, 'workspace-account')
    if view == 'reset':
        if not (accounts_ready() and contact_ready()):
            body = auth_shell('Password reset unavailable', 'Email-based password recovery is currently offline. Contact support if you need help accessing your account.', '', back)
        elif token:
            body = auth_shell('Set a new password', 'Saving a new password signs out all other active sessions.', '<form method="post" class="auth__form" data-route="reset" novalidate><input type="hidden" name="token" value="' + escape(token, quote=True) + '">' + field(
                'reset-password', 'New password', 'password', 'new-password', PASSWORD_RULE) + '<button class="btn btn--primary btn--block" type="submit">Update password</button></form>', back)
        else:
            body = auth_shell('Reset password', 'Enter your account email to receive a 30-minute recovery link.', '<form method="post" class="auth__form" data-route="forgot" data-done="If an account matches that email address, a recovery link has been sent." novalidate>' + field(
                'forgot-email', 'Email address', 'email', 'email', 'maxlength="254" autofocus') + '<button class="btn btn--primary btn--block" type="submit">Send recovery link</button></form>', back)
        return simple('Reset password | Artha', 'Reset your Artha account password.', '/account/reset', body, True, 'workspace-account')
    if user:
        return simple('Your account | Artha', 'Manage your Artha account.', '/account', dashboard(*user), True, 'workspace-account')
    if view == 'new':
        body = auth_shell('Create an account', 'Sync your watchlist, price thresholds, and post-close filing digests.', register_form(), 'Already registered? <a href="/account">Sign in</a>')
        return simple('Create account | Artha', 'Create a free Artha account.', '/account/new', body, True, 'workspace-account')
    body = auth_shell('Sign in to Artha', 'Access your synced watchlist, alerts, and filing digests.', signin_form(), 'New to Artha? <a href="/account/new">Create an account</a>')
    return simple('Sign in | Artha', 'Sign in to your Artha account.', '/account', body, True, 'workspace-account')


def contact_page():
    body = '<h1>Contact Artha</h1><p>Send feedback, report a data issue, or ask about your privacy. Please do not include passwords or sensitive financial information.</p>'
    if contact_ready():
        body += '''<form id="contact-form"><label>Your name<input name="name" required maxlength="100" autocomplete="name"></label><label>Email address<input name="email" type="email" required maxlength="254" autocomplete="email"></label><label>Message<textarea name="message" required minlength="10" maxlength="5000" rows="7"></textarea></label><label class="honeypot" aria-hidden="true">Leave blank<input name="website" tabindex="-1" autocomplete="off"></label><p>We use your details to respond. Read our <a href="/privacy">privacy policy</a>.</p><button type="submit">Send message</button><p id="contact-status" role="status" aria-live="polite"></p></form>'''
    else:
        body += '<p>The contact form is currently unavailable. Please email us instead.</p>'
    body += f'<p>You can contact support directly at <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a>. Do not send passwords or sensitive financial information.</p>'
    return simple('Contact Artha | Feedback and Support', 'Contact Artha about company research, data corrections, account support or privacy.', '/contact', body)


def api_docs_page():
    from api_keys import DAILY_API_LIMIT, DAILY_EXPORT_LIMIT, MAX_KEYS_PER_USER

    endpoints = (
        ('health', 'Check API status, version and access.'),
        ('sectors', 'List sectors, company counts and subtypes.'),
        ('indices', 'List index symbols and available history.'),
        ('indices/{symbol}', 'Weekly index prices. Use start, end, limit and offset.'),
        ('companies', 'Search by q, sector, subtype or has_research (true or false). Page with limit and offset.'),
        ('companies/{symbol}', 'Look up a company, its sector and research coverage.'),
        ('companies/{symbol}/fundamentals', 'Financial statements, annual figures, ratios and metrics.'),
        ('companies/{symbol}/shareholding', 'Official NSE XBRL shareholding, named major holders and pledges.'),
        ('companies/{symbol}/reports', 'Brokerage reports from the last 100 days and analyst consensus. Use limit and offset.'),
        ('companies/{symbol}/valuation', 'Archetype model, five-year valuation bands and guardrails.'),
        ('companies/{symbol}/prices', 'Daily prices and volume. Use start and end (YYYY-MM-DD), limit and offset.'),
        ('companies/{symbol}/news', 'News and filings, newest first. Use limit and offset.'),
        ('companies/{symbol}/research', 'Full company research snapshot.'),
        ('companies/{symbol}/export.xlsx', 'Download a formatted 7-sheet Excel workbook.'),
        ('ipos', 'List open, upcoming, closed and listed Indian IPOs.'),
        ('screener', 'Combine filters such as sector, min_roe and max_pe. Order with sort and dir (asc or desc). Page with limit and offset.'),
    )
    rows = ''.join(f'<tr><td><code>GET /api/v1/{path}</code></td><td>{description}</td></tr>' for path, description in endpoints)
    base = escape(site_url()) + '/api/v1'
    opts = ''.join(f'<option value="{escape(opt, quote=True)}">{escape(opt)}</option>' for opt in BETA_USECASES)
    form_html = (
        f'''<form method="post" class="auth__form beta-form" data-route="beta" data-done="You are on the Artha API &amp; MCP Beta waitlist. We will reach out with early access details." novalidate>
{field('beta-name', 'Full name', 'text', 'name', 'maxlength="100"')}
{field('beta-email', 'Email address', 'email', 'email', 'maxlength="254"')}
<div class="field"><div class="field__label"><label for="beta-org">Role or organization (optional)</label></div><div class="field__control"><input id="beta-org" name="org" type="text" autocomplete="organization" maxlength="120" aria-describedby="beta-org-help"></div><p class="field__help" id="beta-org-help"></p></div>
<div class="field"><div class="field__label"><label for="beta-usecase">Primary interest</label></div><div class="field__control"><select id="beta-usecase" name="usecase">{opts}</select></div></div>
<div class="field"><div class="field__label"><label for="beta-notes">What are you building or reviewing? (optional)</label></div><div class="field__control"><textarea id="beta-notes" name="notes" rows="3" maxlength="1000" placeholder="e.g. Excel DCF templates, MCP tools for Claude/Gemini, research feedback..."></textarea></div></div>
<label class="honeypot" aria-hidden="true">Leave blank<input id="beta-website" name="website" tabindex="-1" autocomplete="off" aria-describedby="beta-website-help"></label><span id="beta-website-help" hidden></span>
<button class="btn btn--primary btn--block" type="submit">Request Beta Access</button>
<p class="form-status" role="status" aria-live="polite"></p>
</form>'''
        if accounts_ready()
        else '<p class="auth__notice">Waitlist signup is temporarily offline while storage is configured. Please write directly below.</p>'
    )
    fb_icon = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>'
    body = f'''<section class="api-hero">
<div>
<h1>Artha REST API v1</h1>
<div class="api-meta-pills">
<span class="api-pill">{DAILY_API_LIMIT} req/day free</span>
<span class="api-pill">{MAX_KEYS_PER_USER} keys/account</span>
<span class="api-pill">{DAILY_EXPORT_LIMIT} .xlsx exports/day</span>
<span class="api-pill">CORS on /api/v1/*</span>
</div>
<div class="api-actions">
<a class="btn btn--primary" href="#api-key-manager">Generate API key</a>
<button type="button" class="btn btn--ghost" data-open-feedback data-topic="API / Developer Docs">Send API feedback {fb_icon}</button>
<noscript><a class="btn btn--ghost" href="/feedback?topic=API+%2F+Developer+Docs">Send API feedback</a></noscript>
</div>
</div>
<div class="api-console">
<div class="code-block"><div class="code-head"><span>curl</span><button type="button" class="btn btn--quiet" data-copy-target="api-curl">Copy</button></div>
<pre tabindex="0"><code id="api-curl">curl -H "Authorization: Bearer $ARTHA_API_KEY" \\
  "{base}/companies/HDFCBANK/fundamentals"</code></pre></div>
<div class="code-block"><div class="code-head"><span>Python · requests</span><button type="button" class="btn btn--quiet" data-copy-target="api-python">Copy</button></div>
<pre tabindex="0"><code id="api-python">import os
import requests

response = requests.get(
    "{base}/screener",
    headers={{"Authorization": "Bearer " + os.environ["ARTHA_API_KEY"]}},
    params={{"min_roe": 15, "sort": "roe", "dir": "desc", "limit": 10}},
    timeout=30,
)
response.raise_for_status()
print(response.json()["data"])</code></pre></div>
</div>
</section>

<section class="ac-card api-key-box" id="api-key-manager" data-max-keys="{MAX_KEYS_PER_USER}">
<div class="api-key-top">
<h2>API keys</h2>
</div>
<noscript><p class="auth__notice">Enable JavaScript to create and manage keys.</p></noscript>
<p id="api-key-status" class="ac-muted" role="status">Checking account access…</p>
<div id="api-key-login" class="api-actions" hidden><a class="btn btn--primary" href="/account">Sign in</a><a class="btn" href="/account/new">Create free account</a></div>
<fieldset id="api-key-controls" hidden>
<form class="api-key-create" method="post">
<label class="field">Key label<input name="label" required maxlength="40" placeholder="Research notebook" autocomplete="off"></label>
<button class="btn btn--primary" type="submit">Generate API Key</button>
</form>
<div class="api-reveal" id="api-key-reveal" role="status" hidden>
<strong>Save this key now — it is hashed at rest and will not be shown again.</strong>
<div class="api-actions"><code id="api-key-value"></code><button class="btn btn--quiet" type="button" data-copy-target="api-key-value">Copy</button></div>
</div>
<p><strong>Active keys</strong> · <span id="api-key-slots" class="mono"></span></p>
<div class="table-wrap" tabindex="0" role="region" aria-label="Active API keys"><table class="api-table">
<thead><tr><th>Label</th><th>Prefix</th><th>Created</th><th id="api-key-usage">Used Today / {DAILY_API_LIMIT}</th><th>Action</th></tr></thead>
<tbody></tbody></table></div>
</fieldset></section>

<section class="ac-section">
<div class="ac-section-head">
<h2>Endpoint reference</h2>
<span class="ac-muted">Replace <code>{{symbol}}</code> with a URL-encoded NSE ticker · paginate with <code>limit</code> (1–500) &amp; <code>meta.next_offset</code></span>
</div>
<div class="table-wrap" tabindex="0" role="region" aria-label="REST endpoints"><table class="api-table">
<thead><tr><th>Endpoint</th><th>Data and query parameters</th></tr></thead><tbody>{rows}</tbody></table></div>
</section>

<section class="api-lower-grid">
<div class="ac-card">
<h2>Authentication &amp; rate limits</h2>
<ul class="api-spec-list">
<li><strong>Authorization header</strong>Send <code>Authorization: Bearer artha_...</code> with each request. Store keys only in <code>ARTHA_API_KEY</code> environment variables, never client code.</li>
<li><strong>Daily quota headers</strong>Inspect <code>X-RateLimit-Limit</code> and <code>X-RateLimit-Remaining</code> on responses. When HTTP <code>429</code> occurs, wait until <code>X-RateLimit-Reset</code> (midnight UTC Unix timestamp).</li>
<li><strong>Browser Excel export</strong>Signed-in web sessions may also download up to {DAILY_EXPORT_LIMIT} formatted 7-sheet workbooks/day directly from company pages.</li>
</ul>
<p class="beta-foot">Questions or institutional requests? Email <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a> or use <a href="/contact">contact support</a>.</p>
</div>
<div class="ac-card" id="beta-waitlist">
<h2>Artha API &amp; MCP (Beta)</h2>
{form_html}
</div>
</section>'''
    return simple('Artha REST API v1 | API keys and documentation',
                  'Generate API keys and query NSE company fundamentals, ownership, prices, valuations and Excel exports.',
                  '/api-docs', body, page='artha-chrome api-docs')


def pricing_page():
    from api_keys import PLANS

    free, pro, builder = plans = (PLANS['free'], PLANS['pro'], PLANS['builder'])

    def icon(path, size=16):
        return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
                f'<path d="{path}"/></svg>')

    def mark(enabled):
        if enabled:
            return f'<span class="pr-check" role="img" aria-label="Included">{icon("M5 12l4 4L19 6")}</span>'
        return '<span class="pr-dash" role="img" aria-label="Not included">—</span>'

    def bar(plan, key):
        ratio = plan[key] / max(p[key] for p in plans)
        return f'<span class="pr-bar" aria-hidden="true"><i style="--p:{ratio:.2%}"></i></span>'

    tiers = (
        (free, 'Create free account', '/account/new', 'M3 12 12 4l9 8-9 8z'),
        (pro, 'Request Pro access', '/api-docs#beta-waitlist', 'M3 8l9-5 9 5-9 5zM3 12l9 5 9-5M3 16l9 5 9-5'),
        (builder, 'Request Ultra access', '/api-docs#beta-waitlist', 'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16'),
    )
    cols = []
    for p, cta, href, symbol in tiers:
        featured = p is pro
        cls = 'pr-tier pr-tier--featured' if featured else 'pr-tier'
        btn_cls = 'btn btn--primary btn--block' if featured else 'btn btn--block'
        unit = '<span class="pr-unit">/mo</span>' if p['price_inr_monthly'] else ''
        badge = ''
        if featured:
            api = pro['api_daily_limit'] / free['api_daily_limit']
            excel = pro['export_daily_limit'] / free['export_daily_limit']
            badge = f'<span class="pr-scale" title="Compared with Free">{api:g}× API · {excel:g}× Excel</span>'
        items = (
            (True, f"<strong>{p['api_daily_limit']:,}</strong> REST API req/day{bar(p, 'api_daily_limit')}"),
            (True, f"<strong>{p['export_daily_limit']:,}</strong> Excel .xlsx exports/day{bar(p, 'export_daily_limit')}"),
            (True, f"<strong>{p['max_keys']}</strong> API keys{bar(p, 'max_keys')}"),
            (True, 'Stock screener, watchlists &amp; alerts'),
            (p is not free, 'Expanded API &amp; Excel quotas'),
            (p['mcp_access'], 'MCP server access'),
        )
        checks = ''.join(
            f'<li{"" if on else " class=\"is-off\""}>{mark(on)}<span class="pr-item">{text}</span></li>'
            for on, text in items
        )
        cols.append(f'''<article class="{cls}">
<div class="pr-tier-head"><h2>{icon(symbol, 18)}{escape(p['name'])}</h2>{badge}</div>
<p class="pr-price">₹{p['price_inr_monthly']:,}{unit}</p>
<a class="{btn_cls}" href="{escape(href, quote=True)}">{escape(cta)}{icon('M4 12h16m-6-6 6 6-6 6')}</a>
<ul class="pr-checks">{checks}</ul>
</article>''')

    body = f'''<section class="pr-hero">
<div><h1>Pricing</h1></div>
<svg class="pr-hero-art" viewBox="0 0 660 220" fill="none" aria-hidden="true">
<defs>
<linearGradient id="pr-metal" x1="0" y1="0" x2="1" y2=".12">
<stop stop-color="currentColor" stop-opacity="0"/>
<stop offset=".18" stop-color="currentColor" stop-opacity=".42"/>
<stop offset=".26" stop-color="currentColor"/>
<stop offset=".34" stop-color="currentColor" stop-opacity=".18"/>
<stop offset=".42" stop-color="currentColor" stop-opacity=".65"/>
<stop offset=".49" stop-color="currentColor" stop-opacity=".08"/>
<stop offset=".59" stop-color="currentColor" stop-opacity=".35"/>
<stop offset=".68" stop-color="currentColor"/>
<stop offset=".78" stop-color="currentColor" stop-opacity=".24"/>
<stop offset=".86" stop-color="currentColor" stop-opacity=".85"/>
<stop offset="1" stop-color="currentColor" stop-opacity="0"/>
</linearGradient>
<pattern id="pr-grid" width="40" height="40" patternUnits="userSpaceOnUse">
<path d="M40 0H0V40" stroke="currentColor" stroke-opacity=".15"/>
</pattern>
<path id="pr-curve" d="M0 182C94 182 125 69 203 100S291 188 370 131 457 27 524 59 598 73 660 13"/>
</defs>
<rect x="40" y="20" width="580" height="180" fill="url(#pr-grid)"/>
<g stroke="currentColor">
<ellipse cx="337" cy="111" rx="265" ry="69" transform="rotate(-13 337 111)" opacity=".24"/>
<ellipse cx="337" cy="111" rx="291" ry="54" transform="rotate(-13 337 111)" opacity=".35" stroke-dasharray="2 5"/>
<path d="M80 75v10m-5-5h10m70 80h10m-5-5v10m155-85h10m-5-5v10m155 80h10m-5-5v10m75-40h10m-5-5v10" opacity=".54"/>
</g>
<path fill="url(#pr-metal)" d="M0 182C94 182 125 69 203 100S291 188 370 131 457 27 524 59 598 73 660 13
C587 161 521 39 449 131S335 201 260 134 91 215 0 182Z"/>
<g stroke="url(#pr-metal)">
<path d="M0 182C120 211 161 74 239 121S341 213 423 132 566 157 660 13"/>
<path d="M0 182C99 198 144 71 221 110S319 202 396 131 540 130 660 13"/>
<path d="M0 182C91 215 185 67 260 134S377 223 449 131 587 161 660 13"/>
<path d="M0 168C95 168 122 50 207 85S285 169 366 115 452 9 526 42 596 57 660 13"/>
</g>
<g stroke="var(--ac-good)">
<path d="M203 100v100m167-69v69M524 59v141" stroke-dasharray="2 4" opacity=".48"/>
<path d="M406 28v52m14-67v55m14-43v42m14-58v38M90 119v50m14-63v41m14-60v48" opacity=".85"/>
<path d="M406 41v26m14-42v25m14-12v17m14-39v17M90 133v22m14-39v19m14-36v23" stroke-width="6"/>
<use href="#pr-curve" stroke-width="2"/>
<use class="pr-trace" href="#pr-curve" stroke="var(--ac-ink)" stroke-width="2.5" stroke-dasharray="52 800"/>
<g fill="var(--ac-bg)" stroke-width="2.5">
<circle cx="203" cy="100" r="5"/><circle cx="370" cy="131" r="5"/><circle cx="524" cy="59" r="5"/>
</g>
<circle class="pr-node" cx="203" cy="100" r="10"/>
<circle class="pr-node" cx="370" cy="131" r="10"/>
<circle class="pr-node" cx="524" cy="59" r="10"/>
</g>
</svg>
</section>
<section class="pr-tiers" aria-label="Plans">{''.join(cols)}</section>'''
    return simple('Pricing | Artha',
                  'Artha Free, Pro and Ultra plans for Indian equity research, Excel exports and NSE REST API access.',
                  '/pricing', body, page='artha-chrome')


def feedback_page():
    opts = ''.join(f'<option value="{escape(t, quote=True)}">{escape(t)}</option>' for t in FEEDBACK_TOPICS)
    pills = ''.join(f'<button type="button" value="{n}" aria-pressed="false">{n}</button>' for n in range(1, 6))
    form_html = (
        f'''<form method="post" class="auth__form beta-form" data-route="feedback" data-done="Thank you! Your feedback has reached the Artha team.">
<input type="hidden" name="page" id="feedback-page" value="">
<div class="field"><div class="field__label"><label for="feedback-topic">Topic</label></div><div class="field__control"><select id="feedback-topic" name="topic">{opts}</select></div></div>
<fieldset class="fb-rating-group"><legend>Rating (optional)</legend>
<input type="hidden" name="rating" id="feedback-rating" value="">
<div class="fb-rating-pills">{pills}</div>
</fieldset>
<div class="field"><div class="field__label"><label for="feedback-message">Your feedback</label></div><div class="field__control"><textarea id="feedback-message" name="message" rows="5" required minlength="10" maxlength="3000" placeholder="What works well, what looks inconsistent, or which API/company metric needs fixing..."></textarea></div></div>
<div class="fb-two-col">
<div class="field"><div class="field__label"><label for="feedback-name">Name (optional)</label></div><div class="field__control"><input id="feedback-name" name="name" type="text" autocomplete="name" maxlength="100" aria-describedby="feedback-name-help"></div><p class="field__help" id="feedback-name-help"></p></div>
<div class="field"><div class="field__label"><label for="feedback-email">Email (optional)</label></div><div class="field__control"><input id="feedback-email" name="email" type="email" autocomplete="email" maxlength="254" aria-describedby="feedback-email-help"></div><p class="field__help" id="feedback-email-help"></p></div>
</div>
<label class="honeypot" aria-hidden="true">Leave blank<input id="feedback-website" name="website" tabindex="-1" autocomplete="off" aria-describedby="feedback-website-help"></label><span id="feedback-website-help" hidden></span>
<button class="btn btn--primary btn--block" type="submit">Send feedback</button>
<p class="form-status" role="status" aria-live="polite"></p>
</form>'''
        if accounts_ready()
        else f'<p class="auth__notice">The feedback form is temporarily offline. Please email <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a>.</p>'
    )
    body = f'''<div class="fb-workspace">
<aside>
<h1>Feedback</h1>
<p class="fb-foot-note">Direct email: <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a>. Never include passwords or sensitive personal information.</p>
</aside>
<section class="ac-card" aria-label="Feedback submission form">
{form_html}
</section>
</div>'''
    return simple('Feedback | Artha Indian Stock Research Engine', 'Share feedback, report data issues, or request features for Artha, the Indian stock research engine.', '/feedback', body, page='artha-chrome feedback-page')


def privacy_page():
    operator = escape(os.environ.get('SITE_OPERATOR', 'Artha'))
    body = f'''<h1>Privacy policy</h1><p>Updated 2 November 2026. This notice explains how {operator} handles information on this website.</p>
<h2>Browsing and hosting</h2><p>Public research can be read without an account. Our hosting provider, Vercel, processes requests and technical information such as IP addresses, browser details and access times to deliver and protect the website.</p>
<h2>Your account</h2><p>If you create an account we store your name, email address, whether you have confirmed it, the date you joined and your password. We email a link to confirm your address; the link works once, for 24 hours. Your password is stored only as a salted scrypt hash; nobody at Artha can read it. Account records are kept in a private database hosted by Upstash, which is never published and has no public profiles. Your details are visible only to you when signed in, and we do not sell or share them. To limit password guessing we briefly keep counts of sign-in attempts per email address and IP address, which expire within an hour.</p>
<h2>Google sign-in</h2><p>If you choose Google sign-in, Google shares your Google account identifier, name and email address with Artha to authenticate you. We do not receive your Google password.</p>
<h2>Sessions</h2><p>A secure, HTTP-only cookie holds a random session key that keeps you signed in for up to seven days. It contains none of your account details. Signing out ends the session on our side as well as in your browser, and you can sign out of every device from your account page.</p>
<h2>Contact messages</h2><p>When the contact form is enabled, we send your name, email address and message through our email provider to the Artha inbox to respond to your request. The same provider sends password reset emails. Messages remain in that inbox until deleted by its operator. Do not send sensitive personal or financial information.</p>
<h2>Optional analytics</h2><p>If Google Analytics is configured, it loads only after you choose to allow analytics. It measures page visits and website usage. Advertising signals and advertising personalization are disabled. Your choice is stored in your browser. You may change it using Cookie settings; declining analytics does not prevent browsing or signing in. Google may process analytics information outside your country.</p>
<h2>Your choices</h2><p>You can browse without an account, decline analytics and sign out at any time. You can see everything we hold about your account on your account page, and delete your account there: deletion erases your name, email and password hash immediately and ends all your sessions. Contact us through the <a href="/contact">contact page</a> for any other request about your information. We may need to verify your identity before responding.</p>
<h2>External links and changes</h2><p>Links to exchanges, company filings and Google lead to services with their own privacy policies. We may update this notice when our services change.</p>'''
    links = []
    for title in re.findall(r'<h2>([^<]+)</h2>', body):
        anchor = title.lower().replace(' ', '-')
        body = body.replace(f'<h2>{title}</h2>', f'<h2 id="{anchor}">{title}</h2>')
        links.append(f'<li><a href="/privacy#{anchor}">{title}</a></li>')
    body = body.replace('<h2 ', '<nav aria-label="Privacy policy sections"><ul>' + ''.join(links) + '</ul></nav><h2 ', 1)
    return simple('Privacy Policy | Artha', 'How Artha handles accounts, sign-in, cookies, optional analytics and contact messages.', '/privacy', body)
