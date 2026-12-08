#!/usr/bin/env python3
"""Pull the last 1.16.5 build number and download URL out of a Paper API reply.

PaperMC retired the v2 API ("sunset", HTTP 410) and v3 answers with a shape
that has changed once already, so the parsing lives in one file with a test
rather than in a heredoc inside a shell script, where a JSON shape change
becomes "n-am putut afla ultimul build" and nothing else.

Prints "<build> <url>" on one line, or nothing if the reply is not usable.
Both v3 shapes are understood: a bare list of builds, and an object whose
"builds" key holds them. The download URL is taken from the reply rather than
composed, because composing one is what broke when v2 went away.
"""
from __future__ import annotations

import json
import sys


def pick(payload):
    """Return (build, url) from a Paper build reply, or (None, None)."""
    builds = payload if isinstance(payload, list) else (
        payload.get("builds") if isinstance(payload, dict) else None)
    if not builds:
        return None, None

    # Newest first is what v3 documents; take the last if it looks oldest-first.
    def number(b):
        for key in ("build", "id", "buildNumber"):
            if key in b:
                try:
                    return int(b[key])
                except (TypeError, ValueError):
                    pass
        return None

    numbered = [(number(b), b) for b in builds]
    numbered = [(n, b) for n, b in numbered if n is not None]
    if not numbered:
        return None, None
    lo, hi = numbered[0][0], numbered[-1][0]
    n, chosen = (numbered[-1] if hi > lo else numbered[0])

    dl = chosen.get("downloads") or {}
    url = None
    # v3 names the server download "server:default"; older replies use
    # "application". Anything with a url is better than giving up.
    for key in ("server:default", "application", "server"):
        entry = dl.get(key)
        if isinstance(entry, dict) and entry.get("url"):
            url = entry["url"]
            break
    if url is None:
        for entry in dl.values():
            if isinstance(entry, dict) and entry.get("url"):
                url = entry["url"]
                break
    return n, url


def main(argv):
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        with open(argv[1]) as fh:
            payload = json.load(fh)
    except Exception:
        return 1
    n, url = pick(payload)
    if n is None or not url:
        return 1
    print(f"{n} {url}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
