# Artha search and accounts setup

Public pages are rendered by `ecc/web/api/pages.py`. Company research and the directory are returned as HTML before JavaScript executes. The existing bearer-key research API remains separate.

## Accounts

Email and password accounts are stored in Upstash Redis, added through the Vercel Marketplace (`vercel integration add upstash/upstash-kv --meta eviction=false`), which sets `KV_REST_API_URL` and `KV_REST_API_TOKEN`. Keep eviction off: evicting would delete users. Without these variables the account pages say accounts are being set up and every account route returns 503.

Passwords are stored as salted scrypt hashes. Sessions are random keys in a seven-day `__Host-` HTTP-only cookie, looked up server-side, so signing out, changing or resetting a password and deleting an account revoke them immediately. Sign-in, registration, password reset and account changes are rate limited per IP, per email and per account. Only the signed-in user can see their own details; there is no public profile or user listing. Sign-in does not unlock the private API. To end every session at once, delete the `sess:*` keys in the Upstash console.

Password reset and email confirmation use the SMTP settings under Contact below. New email accounts are sent a single-use 24-hour confirmation link (`/account/verify`) and the account page shows Confirmed or Not confirmed with a resend button; a completed password reset also confirms the email. Until SMTP exists, the "Forgot password?" link is hidden, `/account/reset` says reset is not available, and accounts stay unconfirmed.

## Google sign-in

Create a Web application OAuth client in Google Cloud. Set the authorized JavaScript origin to `https://artha-ruddy.vercel.app`. Configure Google branding with the Artha home page and `/privacy`. Add `GOOGLE_CLIENT_ID` to Vercel Production. No Google client secret is needed for the GIS ID-token flow used here. Google sign-ins become accounts keyed by the Google subject, separate from any email and password account with the same address. `SESSION_SECRET` is no longer used and can be removed.

## Analytics and Search Console

Create a GA4 web data stream and set `GA_MEASUREMENT_ID` (G-...). Tracking starts only after analytics consent. Create a Search Console URL-prefix property for `https://artha-ruddy.vercel.app/`, select HTML meta-tag verification and set `GOOGLE_SITE_VERIFICATION` to the content value. Redeploy, verify ownership in Search Console, then submit `https://artha-ruddy.vercel.app/sitemap.xml`. Search ranking and indexing are not guaranteed by these changes.

## Contact and policy

Set `SITE_OPERATOR` to the operator's correct name. For account mail verify arthaa.xyz in Resend and set sensitive RESEND_API_KEY in the Production environment. The default sender is Artha <accounts@arthaa.xyz>. Set SITE_URL=https://arthaa.xyz. CONTACT_FROM overrides the sender. CONTACT_TO enables the support form separately. Configure RESEND_API_KEY in GitHub Actions secrets separately for scheduled digests. Redeploy after changing Vercel variables. Keep ARTHA_MFA_KEY as a stable sensitive Fernet key across deployments. Replacing it without migrating enrolled users will break app codes. Never commit keys or email links. For alternative SMTP delivery set `CONTACT_TO`, `CONTACT_FROM`, `SMTP_HOST`, `SMTP_PORT` (default 465, implicit TLS), `SMTP_USER` and sensitive `SMTP_PASSWORD`. Use a verified sender allowed by the SMTP provider. Contact is enabled only when these settings exist; successful delivery must be tested with the owner's inbox. The current honeypot and per-browser cooldown are basic spam controls; add a provider-backed challenge/shared rate limiter if abuse occurs. Confirm the operator name, actual inbox retention and provider practices in the privacy policy before activating email collection.

Never put secrets in client-side JavaScript or commit them. Production environment changes require a new deployment. Account sign-in, real email delivery, analytics events and ownership verification cannot be fully tested without their respective configured accounts.

## Checks

Install `ecc/web/requirements.txt` into a local virtual environment, then run `python -m unittest discover -s ecc/api -v`. Verify the existing API still returns 401 without its bearer key. Verify `/companies/HDFCBANK` returns research in the HTML, the legacy company URL redirects with 301, and unknown company URLs return 404.
