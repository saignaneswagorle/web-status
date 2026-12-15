#!/usr/bin/env python3
"""SSL report (runs on the 1st and 15th of each month).

Checks the certificate of every https:// site in .upptimerc.yml and posts one
Slack message listing the certificates that expire within the next 30 days
(or already have), soonest first.
Without SLACK_WEBHOOK_URL set, it only prints the message.
"""
import datetime as dt
import json
import os
import re
import subprocess
import urllib.request
from urllib.parse import urlparse


def hosts(config=".upptimerc.yml"):
    with open(config) as f:
        urls = re.findall(r"^\s*url:\s*(\S+)", f.read(), re.M)
    return sorted({urlparse(u).hostname for u in urls if u.startswith("https://")})


def expiry(host, port=443):
    """Return the certificate's expiry date, or None if it can't be read."""
    try:
        pem = subprocess.run(
            ["openssl", "s_client", "-connect", f"{host}:{port}", "-servername", host],
            input=b"", capture_output=True, timeout=20,
        ).stdout
        out = subprocess.run(
            ["openssl", "x509", "-noout", "-enddate"],
            input=pem, capture_output=True, timeout=10,
        ).stdout.decode()
    except subprocess.TimeoutExpired:
        return None
    m = re.search(r"notAfter=(.+)", out)
    if not m:
        return None
    return dt.datetime.strptime(" ".join(m.group(1).split()), "%b %d %H:%M:%S %Y %Z").date()


def build_message(results, today, window_days=30):
    """results: {host: expiry date or None}. Soonest expiry first."""
    cutoff = today + dt.timedelta(days=window_days)
    due = sorted((d, h) for h, d in results.items() if d and d <= cutoff)
    unreadable = sorted(h for h, d in results.items() if d is None)

    if not due:
        lines = [f":white_check_mark: No SSL certs expiring in the next {window_days} days."]
    else:
        lines = [f":warning: SSL certs expiring in the next {window_days} days ({len(due)}):"]
        for d, h in due:
            days = (d - today).days
            date = f"{d.strftime('%b')} {d.day}, {d.year}"
            when = ("EXPIRED" if days < 0 else "expires TODAY" if days == 0
                    else f"{days} day{'s' if days != 1 else ''}")
            lines.append(f"• {h} – {date} ({when})")
    if unreadable:
        lines.append(f"Couldn't check: {', '.join(unreadable)}")
    return "\n".join(lines)


def main():
    results = {h: expiry(h) for h in hosts()}
    text = build_message(results, dt.date.today())
    print(text)
    webhook = os.environ.get("SLACK_WEBHOOK_URL")
    if webhook:
        req = urllib.request.Request(
            webhook, data=json.dumps({"text": text}).encode(),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=20)


if __name__ == "__main__":
    main()
