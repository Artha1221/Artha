"""Daily post-close watchlist alert digest sender (no-op cleanly if Redis/SMTP not configured)."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
sys.path.insert(0, str(WEB))

import alerts_engine  # noqa: E402
import site_services as accounts  # noqa: E402
from site_pages import site_url  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))


def main() -> int:
    if not (accounts.accounts_ready() and accounts.email_ready()):
        print("Alert digest skipped: Upstash Redis or mail credentials are not configured.")
        return 0
    if os.environ.get("ARTHA_SEND_ALERTS") == "0":
        print("Alert digest disabled by ARTHA_SEND_ALERTS=0.")
        return 0

    today = datetime.now(IST).date().isoformat()
    subscribers = accounts.redis(["SMEMBERS", "alert_subscribers"])[0] or []
    sent_count = 0
    failed_count = 0

    for uid in subscribers:
        user = accounts.get_user(uid)
        if not user or not user.get("verified") or not user.get("email"):
            continue
        state = accounts.get_alerts(uid)
        if not state.get("emailDigest") or state.get("lastSentDate") == today:
            continue
        evaluated = alerts_engine.evaluate_alerts(state.get("rules") or [])
        triggered = [x for x in evaluated if x.get("triggered")]
        if not triggered:
            continue
        subject, body = alerts_engine.format_digest_email(user.get("name", ""), triggered, site_url())
        try:
            accounts.send_mail(user["email"], subject, body)
            accounts.set_alerts(uid, {**state, "lastSentDate": today})
            sent_count += 1
        except Exception as exc:
            failed_count += 1
            print(f"Alert digest failed for {uid}: {exc}")

    print(f"Alert digest finished: subscribers={len(subscribers)} sent={sent_count} failed={failed_count} date={today}")
    return 1 if failed_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
