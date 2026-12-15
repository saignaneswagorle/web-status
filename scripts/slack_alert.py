#!/usr/bin/env python3
"""Slack alert when a site goes down or comes back up.

Runs on Upptime's incident issues (opened / closed) and posts a short message
with the time in Eastern, without GitHub links. Issues closed by hand (not by
Upptime's "**Resolved:**" comment) are ignored.
"""
import datetime as dt
import json
import os
import urllib.request
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def parse_time(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


def fmt_time(t):
    return t.astimezone(ET).strftime("%Y-%m-%d %H:%M:%S") + " ET"


def fmt_duration(seconds):
    m = int(seconds // 60)
    if m < 60:
        return f"{max(m, 1)} min"
    h, m = divmod(m, 60)
    if h < 24:
        return f"{h} h {m} min"
    d, h = divmod(h, 24)
    return f"{d} d {h} h"


def site_name(title):
    """'🛑 example.org is down' / '⚠️ example.org has degraded performance' -> 'example.org'"""
    rest = title.split(" ", 1)[1] if " " in title else title
    for suffix in (" is down", " has degraded performance"):
        if rest.endswith(suffix):
            return rest[: -len(suffix)]
    return rest


def build_message(action, issue, resolved=True):
    """Return the Slack text, or None if nothing should be posted."""
    title = issue["title"]
    name = site_name(title)
    degraded = "degraded" in title
    if action == "opened":
        line = f"🟨 {name} is slow (degraded performance)" if degraded else f"🟥 {name} is down"
        return f"{line}\nTime: {fmt_time(parse_time(issue['created_at']))}"
    if action == "closed" and resolved:
        opened, closed = parse_time(issue["created_at"]), parse_time(issue["closed_at"])
        line = f"🟩 {name} is back to normal speed" if degraded else f"🟩 {name} is back up"
        return (f"{line}\nTime: {fmt_time(closed)}\n"
                f"{'Slow' if degraded else 'Down'} for: {fmt_duration((closed - opened).total_seconds())}")
    return None


def closed_by_upptime(issue):
    """True if the last comment is Upptime's '**Resolved:**' note."""
    req = urllib.request.Request(
        issue["comments_url"] + "?per_page=100",
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "Accept": "application/vnd.github+json"},
    )
    comments = json.load(urllib.request.urlopen(req, timeout=20))
    return bool(comments) and comments[-1]["body"].startswith("**Resolved:**")


def main():
    event = json.load(open(os.environ["GITHUB_EVENT_PATH"]))
    action, issue = event["action"], event["issue"]
    resolved = closed_by_upptime(issue) if action == "closed" else True
    text = build_message(action, issue, resolved)
    print(text or "Nothing to send.")
    webhook = os.environ.get("SLACK_WEBHOOK_URL")
    if text and webhook:
        req = urllib.request.Request(
            webhook, data=json.dumps({"text": text}).encode(),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=20)


if __name__ == "__main__":
    main()
