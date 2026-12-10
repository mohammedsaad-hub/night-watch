"""Replay a night file against a running service and diff every graded field.

Usage: python tests/replay.py <night.json> [base_url]
Deliveries sharing a wave block are sent concurrently in the listed order with a small stagger.
"""
import asyncio
import json
import sys
import uuid

import httpx

GRADED = ("decision", "reason_codes", "matched_rules", "actions", "balance_after", "facts")


def diff(exp_status, exp_body, status, body):
    errs = []
    if status != exp_status:
        errs.append(f"status {status} != {exp_status}")
    if "error" in exp_body or "error" in (body or {}):
        if (body or {}).get("error") != exp_body.get("error"):
            errs.append(f"error {body} != {exp_body}")
        return errs
    for k in GRADED:
        if k not in exp_body:
            continue
        if k == "facts":
            for fk, fv in exp_body["facts"].items():
                got = (body.get("facts") or {}).get(fk, "<absent>")
                if got != fv or type(got) != type(fv):
                    errs.append(f"facts.{fk}: {got!r} != {fv!r}")
            continue
        if body.get(k) != exp_body[k]:
            errs.append(f"{k}: {body.get(k)!r} != {exp_body[k]!r}")
    return errs


async def main(path, base):
    night = json.load(open(path, encoding="utf-8"))
    sid = f"T-{uuid.uuid4().hex[:8]}"
    deliveries = night["deliveries"]
    fails = 0
    async with httpx.AsyncClient(base_url=base, timeout=10) as c:
        i = 0
        while i < len(deliveries):
            d = deliveries[i]
            if d.get("wave") == "seq":
                group = [d]
                i += 1
            else:
                blk = (d.get("wave"), d.get("block"))
                group = []
                while i < len(deliveries) and (deliveries[i].get("wave"), deliveries[i].get("block")) == blk:
                    group.append(deliveries[i])
                    i += 1

            async def send(dd, delay):
                await asyncio.sleep(delay)
                ev = dict(dd["event"])
                if "session_id" in ev:
                    ev["session_id"] = sid
                r = await c.post("/decide", content=json.dumps(ev))
                try:
                    b = r.json()
                except Exception:
                    b = None
                return dd, r.status_code, b

            res = await asyncio.gather(*[send(dd, k * 0.03) for k, dd in enumerate(group)])
            for dd, st, b in res:
                e = diff(dd["status"], dd["body"], st, b)
                seq = dd["event"].get("seq")
                if e:
                    fails += 1
                    print(f"FAIL seq={seq} {dd['event'].get('type')}: " + "; ".join(e))
                else:
                    print(f"ok   seq={seq} {dd['event'].get('type')}")
    print(f"{len(deliveries) - fails}/{len(deliveries)} deliveries match")
    return fails


if __name__ == "__main__":
    base = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000"
    sys.exit(1 if asyncio.run(main(sys.argv[1], base)) else 0)
