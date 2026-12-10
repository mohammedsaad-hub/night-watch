"""Per-night state, ordering and the decision pipeline (Problem Statement sections 6 and 10)."""
import asyncio
import json
import logging
from datetime import datetime

from .evaluator import evaluate, facts_read
from .features import BUILTINS, FEATURES, MISSING, fact_value
from .validation import MONEY, MONEY_IN, MONEY_OUT
from . import compiler

log = logging.getLogger("nightwatch")

ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}
SEVERITY = {"APPROVE": 0, "HOLD": 1, "DECLINE": 2}


def payload_key(ev):
    e = {k: v for k, v in ev.items() if k != "received_at"}
    return json.dumps(e, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def parse_ts(s):
    dt = datetime.fromisoformat(s)  # always +06:00, i.e. Dhaka wall clock
    return dt.timestamp(), dt


class Ruleset:
    def __init__(self, raw, compiled_rules):
        default = (raw or {}).get("default") or {}
        self.default_decision = default.get("decision", "APPROVE")
        self.default_reason = default.get("reason", "NONE")
        self.version = (raw or {}).get("version")
        self.rules = compiled_rules  # enabled only, sorted
        self.facts = []
        for r in self.rules:
            facts_read(r["when"], self.facts)


def build_ruleset(raw):
    """Returns (Ruleset, ok). Compiles every enabled rule; a rule that fails is dropped."""
    rules = []
    ok = True
    for r in (raw or {}).get("rules") or []:
        if not r.get("enabled", True):
            continue
        try:
            c = compiler.compile_rule(r.get("text") or "")
        except Exception as exc:  # keep the night going with the rest
            log.warning("compile failed for %s: %s", r.get("id"), exc)
            ok = False
            continue
        log.info("compiled %s: %s", r.get("id"), json.dumps(c, ensure_ascii=False))
        c = dict(c)
        c["id"] = r.get("id")
        c["priority"] = r.get("priority", 0)
        rules.append(c)
    rules.sort(key=lambda c: (c["priority"], c["id"]))
    return Ruleset(raw, rules), ok


class Session:
    def __init__(self, sid, start_event):
        cfg = start_event["config"]
        self.sid = sid
        self.gap_ms = cfg.get("gap_timeout_ms", 1500)
        self.capacity = cfg.get("hold_capacity_per_hour", 0)
        self.accounts = {a["account_id"]: a for a in cfg.get("accounts", [])}
        self.avail = {a["account_id"]: a["balance"] for a in cfg.get("accounts", [])}
        self.frozen = set()
        self.confirmed_fraud = set()
        self.holds = {}  # seq -> {"account", "amount", "receiver", "open"}
        self.hold_used = {}  # (date, hour) -> count
        self.history = []  # (t, event)
        self.by_seq = {}  # seq -> event (processed)
        self.responses = {}  # seq -> (status, body, payload_key)
        self.given_up = set()
        self.pending = {}  # seq -> (event, key, future)
        self.arrived = {}  # seq -> loop time the pending event arrived
        self.next_seq = 1
        self.timer = None
        self.timer_seq = None
        self.ruleset = Ruleset({}, [])

    # ---------- ordering ----------
    async def submit(self, ev):
        seq = ev["seq"]
        key = payload_key(ev)
        if seq in self.responses:
            status, body, k = self.responses[seq]
            if k != key:
                return 409, {"error": "PAYLOAD_MISMATCH"}
            return status, body
        if seq in self.pending:
            _, k, fut = self.pending[seq]
            if k != key:
                return 409, {"error": "PAYLOAD_MISMATCH"}
            return await asyncio.shield(fut)
        if seq < self.next_seq or seq in self.given_up:
            return 409, {"error": "STALE_SEQ"}
        fut = asyncio.get_running_loop().create_future()
        self.pending[seq] = (ev, key, fut)
        self.arrived[seq] = asyncio.get_running_loop().time()
        self.drain()
        return await asyncio.shield(fut)

    def drain(self):
        while self.next_seq in self.pending:
            seq = self.next_seq
            ev, key, fut = self.pending.pop(seq)
            self.arrived.pop(seq, None)
            try:
                status, body = self.process(ev)
            except Exception:
                log.exception("processing failed for seq %s", seq)
                status, body = 200, dict(ACK)
            self.responses[seq] = (status, body, key)
            self.next_seq += 1
            if not fut.done():
                fut.set_result((status, body))
        self._arm_timer()

    def _arm_timer(self):
        # Wait gap_timeout_ms from the arrival of the oldest event stuck behind the gap.
        if self.pending:
            if self.timer is None or self.timer_seq != self.next_seq:
                if self.timer is not None:
                    self.timer.cancel()
                self.timer_seq = self.next_seq
                loop = asyncio.get_running_loop()
                oldest = min(self.arrived.values()) if self.arrived else loop.time()
                delay = max(0.0, oldest + self.gap_ms / 1000.0 - loop.time())
                self.timer = loop.call_later(delay, self._give_up, self.next_seq)
        elif self.timer is not None:
            self.timer.cancel()
            self.timer = None
            self.timer_seq = None

    def _give_up(self, seq):
        self.timer = None
        self.timer_seq = None
        if self.next_seq == seq and seq not in self.pending and self.pending:
            # Give up every missing slot below the first event that is waiting.
            first = min(self.pending)
            while self.next_seq < first:
                self.given_up.add(self.next_seq)
                self.next_seq += 1
        self.drain()

    # ---------- processing ----------
    def process(self, ev):
        typ = ev["type"]
        t, dt = parse_ts(ev["ts"])
        seq = ev["seq"]
        status, body = 200, dict(ACK)
        if typ == "SESSION_START":
            rs, ok = build_ruleset(ev["config"].get("rules"))
            self.ruleset = rs
        elif typ == "RULES_UPDATE":
            rs, ok = build_ruleset(ev.get("rules"))
            self.ruleset = rs
        elif typ == "ANALYST_VERDICT":
            self.verdict(ev)
        elif typ in MONEY:
            body = self.money(ev, t, dt)
        self.by_seq[seq] = ev
        self.history.append((t, ev))
        return status, body

    def verdict(self, ev):
        ref = ev["ref_seq"]
        target = self.by_seq.get(ref)
        if target is None:
            return
        h = self.holds.get(ref)
        if h and h["open"]:
            h["open"] = False
            if ev["verdict"] == "FRAUD":
                self.avail[h["account"]] += h["amount"]
            else:
                if h["receiver"] is not None and h["receiver"] in self.avail:
                    self.avail[h["receiver"]] += h["amount"]
        if ev["verdict"] == "FRAUD" and target.get("type") == "TRANSFER":
            self.confirmed_fraud.add(target["counterparty"].get("account_id"))

    def money(self, ev, t, dt):
        typ = ev["type"]
        acct = ev["account_id"]
        amt = ev["amount"]
        if typ in MONEY_IN:
            self.avail[acct] += amt
            return self._resp("APPROVE", ["NONE"], [], [], acct, None,
                              f"APPROVE: money in ({typ}) credited {amt} Taka; no rules apply.")
        if acct in self.frozen:
            return self._resp("DECLINE", ["ACCOUNT_FROZEN"], [], [], acct, None,
                              "DECLINE: the source account is frozen.")
        bal = self.avail[acct]
        if bal < amt:
            return self._resp("DECLINE", ["INSUFFICIENT_FUNDS"], [], [], acct, None,
                              f"DECLINE: available balance {bal} is lower than amount {amt}.")
        # Rule engine
        ctx = {"balance_before": bal, "confirmed_fraud": self.confirmed_fraud, "history": self.history}
        cache = {}

        def get(name):
            if name not in cache:
                cache[name] = fact_value(name, ev, t, dt, ctx)
            return cache[name]

        matched = []
        for r in self.ruleset.rules:
            if evaluate(r["when"], get):
                matched.append(r)
                if r["stop"]:
                    break
        facts = {}
        for name in self.ruleset.facts:
            if name in FEATURES or name in BUILTINS:
                v = get(name)
                facts[name] = None if v is MISSING else v
        if matched:
            decision = max((r["then"]["decision"] for r in matched), key=lambda d: SEVERITY.get(d, 0))
            # Organizer clarification: reasons only from matched rules whose decision is the winning one.
            reasons = []
            for r in matched:
                if r["then"]["decision"] != decision:
                    continue
                rc = r["then"]["reason"]
                if rc not in reasons:
                    reasons.append(rc)
            if len(reasons) > 1 and "NONE" in reasons:
                reasons.remove("NONE")
        else:
            decision = self.ruleset.default_decision
            reasons = [self.ruleset.default_reason or "NONE"]
        matched_ids = [r["id"] for r in matched]
        actions = []
        if decision == "HOLD":
            hk = (dt.date(), dt.hour)
            if self.hold_used.get(hk, 0) >= self.capacity:
                decision = "APPROVE"
                reasons = ["HOLD_CAPACITY_EXCEEDED"]
            else:
                self.hold_used[hk] = self.hold_used.get(hk, 0) + 1
        if decision == "DECLINE" and any(r["then"]["decision"] == "DECLINE" and r["then"].get("freeze")
                                         for r in matched):
            actions = [{"type": "FREEZE", "account_id": acct}]
            self.frozen.add(acct)
        receiver = None
        if typ == "TRANSFER" and ev.get("rail") == "INTERNAL":
            receiver = ev["counterparty"].get("account_id")
        if decision == "APPROVE":
            self.avail[acct] -= amt
            if receiver is not None and receiver in self.avail:
                self.avail[receiver] += amt
        elif decision == "HOLD":
            self.avail[acct] -= amt
            self.holds[ev["seq"]] = {"account": acct, "amount": amt, "receiver": receiver, "open": True}
        expl = self._explain(decision, matched_ids, reasons, facts)
        return self._resp(decision, reasons, matched_ids, actions, acct, facts, expl)

    def _explain(self, decision, matched_ids, reasons, facts):
        fs = ", ".join(f"{k}={json.dumps(v)}" for k, v in facts.items())
        if matched_ids:
            head = f"{decision} by {', '.join(matched_ids)} ({', '.join(reasons)})"
        else:
            head = f"{decision} by default ({', '.join(reasons)})"
        return head + (f"; facts: {fs}." if fs else ".")

    def _resp(self, decision, reasons, matched, actions, acct, facts, expl):
        body = {"decision": decision, "reason_codes": reasons, "matched_rules": matched,
                "actions": actions, "balance_after": self.avail[acct]}
        if facts is not None:
            body["facts"] = facts
        else:
            body["facts"] = {}
        body["explanation"] = expl
        return body
