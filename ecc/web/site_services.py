"""Google identity and contact delivery configuration; no research API privileges."""
import base64
import hashlib
import hmac
import json
import os
import time
from html import escape

from site_pages import simple


def seal(value):
    secret = os.environ['SESSION_SECRET']
    body = base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip('=')
    return body + '.' + hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()


def unseal(value):
    try:
        body, signature = value.split('.')
        expected = hmac.new(os.environ['SESSION_SECRET'].encode(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return None
        data = json.loads(base64.urlsafe_b64decode(body + '=' * (-len(body) % 4)))
        return data if data['exp'] > time.time() else None
    except (ValueError, KeyError, TypeError):
        return None


def auth_ready():
    return bool(os.environ.get('GOOGLE_CLIENT_ID') and len(os.environ.get('SESSION_SECRET', '')) >= 32)


def contact_ready():
    return all(os.environ.get(k) for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'CONTACT_TO', 'CONTACT_FROM'))


def account_page():
    body = '<h1>Your Artha account</h1><p>Sign up or log in with your Google account. You can browse all public research without signing in.</p><div id="account-status" role="status"></div><div id="google-signin"></div><button id="logout" hidden>Log out</button><p>By continuing, you acknowledge our <a href="/privacy">privacy policy</a>.</p>'
    if not auth_ready():
        body += '<p>Google sign-in is being configured. Please check back soon.</p>'
    return simple('Sign up or Log in | Artha', 'Access your Artha account using Google.', '/account', body, True)


def contact_page():
    body = '<h1>Contact Artha</h1><p>Send feedback, report a data issue, or ask about your privacy. Please do not include passwords or sensitive financial information.</p>'
    if contact_ready():
        body += '''<form id="contact-form"><label>Your name<input name="name" required maxlength="100" autocomplete="name"></label><label>Email address<input name="email" type="email" required maxlength="254" autocomplete="email"></label><label>Message<textarea name="message" required minlength="10" maxlength="5000" rows="7"></textarea></label><label class="honeypot" aria-hidden="true">Leave blank<input name="website" tabindex="-1" autocomplete="off"></label><p>We use your details to respond. Read our <a href="/privacy">privacy policy</a>.</p><button type="submit">Send message</button><p id="contact-status" role="status" aria-live="polite"></p></form>'''
    else:
        body += '<p>The contact form is being connected to our inbox. Please check back soon.</p>'
    return simple('Contact Artha | Feedback and Support', 'Contact Artha about company research, data corrections, account support or privacy.', '/contact', body)


def privacy_page():
    operator = escape(os.environ.get('SITE_OPERATOR', 'Artha'))
    body = f'''<h1>Privacy policy</h1><p>Updated 2 November 2026. This notice explains how {operator} handles information on this website.</p>
<h2>Browsing and hosting</h2><p>Public research can be read without an account. Our hosting provider, Vercel, processes requests and technical information such as IP addresses, browser details and access times to deliver and protect the website.</p>
<h2>Google sign-in</h2><p>When enabled, Google sign-in shares your Google account identifier, name and email address with Artha to authenticate you. We do not receive your Google password. A secure, HTTP-only session cookie keeps you signed in for up to seven days. Logging out removes that cookie. This version does not store a separate account database or grant private API access through Google sign-in.</p>
<h2>Contact messages</h2><p>When the contact form is enabled, we send your name, email address and message through our email provider to the Artha inbox to respond to your request. Messages remain in that inbox until deleted by its operator. Do not send sensitive personal or financial information.</p>
<h2>Optional analytics</h2><p>If Google Analytics is configured, it loads only after you choose to allow analytics. It measures page visits and website usage. Advertising signals and advertising personalization are disabled. Your choice is stored in your browser. You may change it using Cookie settings; declining analytics does not prevent browsing or signing in. Google may process analytics information outside your country.</p>
<h2>Your choices</h2><p>You can browse without signing in, decline analytics, log out and clear browser data. Contact us through the <a href="/contact">contact page</a> to request access, correction or deletion of information you provided. We may need to verify your identity before responding.</p>
<h2>External links and changes</h2><p>Links to exchanges, company filings and Google lead to services with their own privacy policies. We may update this notice when our services change.</p>'''
    return simple('Privacy Policy | Artha', 'How Artha handles Google sign-in, cookies, optional analytics and contact messages.', '/privacy', body)
