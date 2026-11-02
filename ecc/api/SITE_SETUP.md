# Artha search and accounts setup

Public pages are rendered by `ecc/web/api/pages.py`. Company research and the directory are returned as HTML before JavaScript executes. The existing bearer-key research API remains separate.

## Google sign-in

Create a Web application OAuth client in Google Cloud. Set the authorized JavaScript origin to `https://artha-ruddy.vercel.app`. Configure Google branding with the Artha home page and `/privacy`. Add `GOOGLE_CLIENT_ID` to Vercel Production. Generate a random secret of at least 32 characters and add it as sensitive `SESSION_SECRET`. No Google client secret is needed for the GIS ID-token flow used here. Google verifies identity; the app keeps a signed seven-day HTTP-only cookie, not a separate user database. Sign-in does not unlock the private API. Rotate SESSION_SECRET to invalidate all sessions.

## Analytics and Search Console

Create a GA4 web data stream and set `GA_MEASUREMENT_ID` (G-...). Tracking starts only after analytics consent. Create a Search Console URL-prefix property for `https://artha-ruddy.vercel.app/`, select HTML meta-tag verification and set `GOOGLE_SITE_VERIFICATION` to the content value. Redeploy, verify ownership in Search Console, then submit `https://artha-ruddy.vercel.app/sitemap.xml`. Search ranking and indexing are not guaranteed by these changes.

## Contact and policy

Set `SITE_OPERATOR` to the operator's correct name. For email delivery set `CONTACT_TO`, `CONTACT_FROM`, `SMTP_HOST`, `SMTP_PORT` (default 465, implicit TLS), `SMTP_USER` and sensitive `SMTP_PASSWORD`. Use a verified sender allowed by the SMTP provider. Contact is enabled only when these settings exist; successful delivery must be tested with the owner's inbox. The current honeypot and per-browser cooldown are basic spam controls; add a provider-backed challenge/shared rate limiter if abuse occurs. Confirm the operator name, actual inbox retention and provider practices in the privacy policy before activating accounts or email collection.

Never put secrets in client-side JavaScript or commit them. Production environment changes require a new deployment. Account sign-in, real email delivery, analytics events and ownership verification cannot be fully tested without their respective configured accounts.

## Checks

Install `ecc/web/requirements.txt` into a local virtual environment, then run `python -m unittest discover -s ecc/api -v`. Verify the existing API still returns 401 without its bearer key. Verify `/companies/HDFCBANK` returns research in the HTML, the legacy company URL redirects with 301, and unknown company URLs return 404.
