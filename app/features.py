"""Keyword table: built-in facts and history features (Rule Language section 2)."""
from datetime import date

from .validation import MONEY_OUT

MISSING = object()  # sentinel for missing / null facts

OUT4 = ("TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY")

# Key extractors: the value shared between the current event and a past event.
KEYS = {
    "account": lambda e: e.get("account_id"),
    "customer": lambda e: (e.get("customer") or {}).get("id") if isinstance(e.get("customer"), dict) else None,
    "card": lambda e: e.get("card_id"),
    "device": lambda e: e.get("device_id"),
    "payee": lambda e: (e.get("counterparty") or {}).get("account_id") if isinstance(e.get("counterparty"), dict) else None,
}


def _fail(e):
    return e.get("success") is False


def _ok(e):
    return e.get("success") is True


def _big(e):
    a = e.get("amount")
    return isinstance(a, int) and not isinstance(a, bool) and a >= 10000


def _small(e):
    a = e.get("amount")
    return isinstance(a, int) and not isinstance(a, bool) and a <= 100


def _new_payee(e):
    cp = e.get("counterparty")
    return not isinstance(cp, dict) or cp.get("first_seen") is None


def _cust_id(e):
    c = e.get("customer")
    return c.get("id") if isinstance(c, dict) else None


def F(kind, types, key, window=None, inc=False, filt=None, field=None):
    return {"kind": kind, "types": set(types), "key": key, "window": window,
            "inc": inc, "filt": filt, "field": field}


FEATURES = {
    "f.agents_90m": F("distinct", ["MFS_CASHOUT"], "account", 90, True, field=lambda e: e.get("agent_id")),
    "f.bills_20m": F("count", ["BILL_PAY"], "account", 20),
    "f.card_30m": F("count", ["CARD_TXN"], "card", 30),
    "f.card_cnt_5m": F("count", ["CARD_TXN"], "card", 5),
    "f.card_count_10m": F("count", ["CARD_TXN"], "card", 10),
    "f.card_max_120m": F("max", ["CARD_TXN"], "card", 120, True),
    "f.card_max_30m": F("max", ["CARD_TXN"], "card", 30),
    "f.card_txn_15m": F("count", ["CARD_TXN"], "card", 15),
    "f.cash_count_60m": F("count", ["MFS_CASHOUT"], "customer", 60),
    "f.cash_max_45m": F("max", ["MFS_CASHOUT"], "account", 45),
    "f.cashouts_10m": F("count", ["MFS_CASHOUT"], "account", 10),
    "f.cp_senders_30m": F("distinct", ["TRANSFER"], "payee", 30, True, field=lambda e: e.get("account_id")),
    "f.cust_amt_60m": F("sum", ["TRANSFER", "LOGIN"], "customer", 60),
    "f.dev_big_60m": F("count", ["TRANSFER", "MFS_CASHOUT"], "device", 60, filt=_big),
    "f.dev_fail_30m": F("count", ["LOGIN"], "device", 30, filt=_fail),
    "f.dev_people_60m": F("distinct", ["LOGIN", "TRANSFER"], "device", 60, field=_cust_id),
    "f.devices_60m": F("distinct", ["LOGIN"], "customer", 60, field=lambda e: e.get("device_id")),
    "f.failed_25m": F("count", ["LOGIN"], "customer", 25, filt=_fail),
    "f.last_memo": F("last", ["TRANSFER"], "account", field=lambda e: e.get("memo")),
    "f.last_out_memo": F("last", ["TRANSFER", "MFS_CASHOUT"], "account", field=lambda e: e.get("memo")),
    "f.last_reset_method": F("last", ["PASSWORD_RESET"], "customer", field=lambda e: e.get("method")),
    "f.mins_since_device_change": F("since", ["DEVICE_CHANGE"], "customer"),
    "f.mins_since_fail": F("since", ["LOGIN"], "customer", filt=_fail),
    "f.mins_since_login": F("since", ["LOGIN"], "customer", filt=_ok),
    "f.mins_since_out": F("since", OUT4, "account"),
    "f.mins_since_reset": F("since", ["PASSWORD_RESET"], "customer"),
    "f.mins_since_sim_swap": F("since", ["SIM_SWAP"], "customer"),
    "f.new_device": F("last", ["DEVICE_CHANGE"], "customer", field=lambda e: e.get("new_device_id")),
    "f.out_cnt_60m": F("count", OUT4, "account", 60),
    "f.out_new_sum_90m": F("sum", ["TRANSFER"], "account", 90, filt=_new_payee),
    "f.out_sum_30m_inc": F("sum", OUT4, "account", 30, True),
    "f.payers_60m": F("distinct", ["TRANSFER"], "payee", 60, field=lambda e: e.get("account_id")),
    "f.senders_15m": F("distinct", ["TRANSFER"], "payee", 15, True, field=lambda e: e.get("account_id")),
    "f.senders_to_cp_60m": F("distinct", ["TRANSFER"], "payee", 60, True, field=lambda e: e.get("account_id")),
    "f.small_card_10m": F("count", ["CARD_TXN"], "card", 10, filt=_small),
    "f.tr_max_60m": F("max", ["TRANSFER"], "account", 60),
}
for n in (20, 30, 45, 60):
    FEATURES[f"f.failed_logins_{n}m"] = F("count", ["LOGIN"], "customer", n, filt=_fail)
for n in (10, 15, 20, 25, 30):
    FEATURES[f"f.out_count_{n}m"] = F("count", OUT4, "account", n)
for n in (15, 30, 60, 90):
    FEATURES[f"f.out_sum_{n}m"] = F("sum", OUT4, "account", n)

BUILTINS = {
    "account.balance", "txn.hour", "txn.geo_is_home", "txn.amount_pct_of_monthly_avg",
    "counterparty.is_new", "counterparty.first_seen_days", "counterparty.confirmed_fraud",
    "counterparty.mins_since_beneficiary_add",
}

EVENT_FIELDS = {
    "event.type", "event.amount", "event.account_id", "event.customer.id", "event.customer.segment",
    "event.customer.age_band", "event.customer.account_age_days", "event.customer.last_active_days",
    "event.customer.avg_monthly_out", "event.customer.home_geo", "event.geo", "event.device_id",
    "event.rail", "event.memo", "event.counterparty.account_id", "event.counterparty.bank",
    "event.counterparty.name", "event.counterparty.first_seen", "event.agent_id", "event.card_id",
    "event.merchant.id", "event.merchant.category", "event.merchant.country", "event.entry_mode",
    "event.biller_category", "event.source", "event.source_country", "event.success",
    "event.old_device_id", "event.new_device_id", "event.method", "event.beneficiary.account_id",
    "event.beneficiary.bank", "event.beneficiary.name", "event.ref_seq", "event.verdict",
}

KNOWN = set(FEATURES) | BUILTINS | EVENT_FIELDS


def _tkey(v):
    # "values of different types differ"
    return (type(v).__name__, v)


def compute_feature(name, cur, cur_t, history):
    """history: list of (t_seconds, event) already processed, in seq order."""
    spec = FEATURES[name]
    keyfn = KEYS[spec["key"]]
    kv = keyfn(cur)
    if kv is None:
        return MISSING
    kind, types, window, filt, field = spec["kind"], spec["types"], spec["window"], spec["filt"], spec["field"]

    def qualifies(t, e):
        if e.get("type") not in types:
            return False
        if keyfn(e) is None or _tkey(keyfn(e)) != _tkey(kv):
            return False
        if window is not None and not (cur_t - window * 60 <= t <= cur_t):
            return False
        if filt is not None and not filt(e):
            return False
        return True

    items = [(t, e) for t, e in history if qualifies(t, e)]
    if spec["inc"] and qualifies(cur_t, cur):
        items.append((cur_t, cur))

    if kind == "count":
        return len(items)
    if kind == "sum":
        total = 0
        for _, e in items:
            a = e.get("amount")
            if isinstance(a, int) and not isinstance(a, bool):
                total += a
        return total
    if kind == "max":
        vals = [e.get("amount") for _, e in items
                if isinstance(e.get("amount"), int) and not isinstance(e.get("amount"), bool)]
        return max(vals) if vals else MISSING
    if kind == "distinct":
        vals = set()
        for _, e in items:
            v = field(e)
            if v is not None:
                vals.add(_tkey(v))
        return len(vals)
    if kind == "since":
        if not items:
            return MISSING
        t, _ = items[-1]
        return int((cur_t - t) // 60)
    if kind == "last":
        if not items:
            return MISSING
        v = field(items[-1][1])
        return MISSING if v is None else v
    return MISSING


def event_field(ev, path):
    cur = ev
    for part in path.split(".")[1:]:
        if not isinstance(cur, dict) or part not in cur:
            return MISSING
        cur = cur[part]
    if cur is None or isinstance(cur, (dict, list)):
        return MISSING if cur is None else cur
    return cur


def compute_builtin(name, ev, t, dhaka_dt, ctx):
    """ctx: dict with available balance, confirmed fraud set, history."""
    typ = ev.get("type")
    out = typ in MONEY_OUT
    if name == "account.balance":
        return ctx["balance_before"] if out else MISSING
    if name == "txn.hour":
        return dhaka_dt.hour if out else MISSING
    if name == "txn.geo_is_home":
        if not out or ev.get("geo") is None:
            return MISSING
        return ev.get("geo") == ev["customer"].get("home_geo")
    if name == "txn.amount_pct_of_monthly_avg":
        if not out:
            return MISSING
        return (ev["amount"] * 100) // max(1, ev["customer"].get("avg_monthly_out") or 0)
    if typ != "TRANSFER":
        return MISSING
    cp = ev["counterparty"]
    if name == "counterparty.is_new":
        return cp.get("first_seen") is None
    if name == "counterparty.first_seen_days":
        fs = cp.get("first_seen")
        if fs is None:
            return MISSING
        return (dhaka_dt.date() - date.fromisoformat(fs)).days
    if name == "counterparty.confirmed_fraud":
        return cp.get("account_id") in ctx["confirmed_fraud"]
    if name == "counterparty.mins_since_beneficiary_add":
        cust = ev["customer"].get("id")
        payee = cp.get("account_id")
        for ht, he in reversed(ctx["history"]):
            if he.get("type") == "BENEFICIARY_ADD" and _cust_id(he) == cust \
                    and (he.get("beneficiary") or {}).get("account_id") == payee:
                return int((t - ht) // 60)
        return MISSING
    return MISSING


def fact_value(name, ev, t, dhaka_dt, ctx):
    if name in FEATURES:
        return compute_feature(name, ev, t, ctx["history"])
    if name in BUILTINS:
        return compute_builtin(name, ev, t, dhaka_dt, ctx)
    if name in EVENT_FIELDS:
        v = event_field(ev, name)
        return MISSING if isinstance(v, (dict, list)) else v
    return MISSING
