#!/usr/bin/env python3
"""Turn one mcsrvstat.us answer into one word.

An outside status service is a datacenter on the internet, so its verdict is a
player's verdict. Keeping the parsing here rather than inline in a workflow
means a failure is a traceback instead of a broken YAML file.
"""
import json
import sys

raw = sys.stdin.read().strip()
if not raw:
    print("service-error")
    sys.exit(0)
try:
    d = json.loads(raw)
except Exception:
    print("parse-error")
    sys.exit(0)
if d.get("online"):
    v = d.get("version")
    if isinstance(v, dict):
        v = v.get("name")
    print(f"ONLINE {v}")
else:
    errs = d.get("debug", {}).get("errors") or []
    why = errs[0].get("message", "") if errs else ""
    print("timeout" if "timed out" in why else "offline")
