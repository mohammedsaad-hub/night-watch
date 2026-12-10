"""Request validation: returns None when valid, else an error code (all HTTP 400)."""
import re
from datetime import datetime

TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+06:00$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

MONEY_IN = {"SALARY_CREDIT", "REMITTANCE_IN"}
MONEY_OUT = {"TRANSFER", "CARD_TXN", "BILL_PAY", "MFS_CASHOUT"}
MONEY = MONEY_IN | MONEY_OUT

SEGMENTS = {"STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"}
AGE_BANDS = {"18-25", "26-35", "36-45", "46-59", "60+"}
RAILS = {"NPSB", "BEFTN", "RTGS", "INTERNAL"}
ENTRY_MODES = {"ONLINE", "POS"}
VERDICTS = {"FRAUD", "LEGIT"}

# field spec kinds: "str", "int", "pos_int", "nonneg_int", "bool", "ts", "date_or_null",
# ("enum", set), ("obj", {...}), "customer", "any", "accounts", "rules"
CUSTOMER = {
    "id": "str", "segment": ("enum", SEGMENTS), "age_band": ("enum", AGE_BANDS),
    "account_age_days": "nonneg_int", "last_active_days": "nonneg_int",
    "avg_monthly_out": "nonneg_int", "home_geo": "str",
}
COUNTERPARTY = {"account_id": "str", "bank": "str", "name": "str", "first_seen": "date_or_null"}
BENEFICIARY = {"account_id": "str", "bank": "str", "name": "str"}
MERCHANT = {"id": "str", "category": "str", "country": "str"}
CONFIG = {
    "night_start": "ts", "night_end": "ts", "hold_capacity_per_hour": "nonneg_int",
    "gap_timeout_ms": "nonneg_int", "accounts": "accounts", "rules": "rules",
}

TYPES = {
    "ANALYST_VERDICT": {"ref_seq": "pos_int", "verdict": ("enum", VERDICTS)},
    "BENEFICIARY_ADD": {"customer": ("obj", CUSTOMER), "beneficiary": ("obj", BENEFICIARY)},
    "BILL_PAY": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "pos_int",
                 "biller_category": "str"},
    "CARD_TXN": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "pos_int",
                 "card_id": "str", "merchant": ("obj", MERCHANT), "entry_mode": ("enum", ENTRY_MODES)},
    "DEVICE_CHANGE": {"customer": ("obj", CUSTOMER), "old_device_id": "str", "new_device_id": "str"},
    "LOGIN": {"customer": ("obj", CUSTOMER), "device_id": "str", "geo": "str", "success": "bool"},
    "MFS_CASHOUT": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "pos_int",
                    "agent_id": "str", "geo": "str", "memo": "opt_str"},
    "PASSWORD_RESET": {"customer": ("obj", CUSTOMER), "device_id": "str", "method": "str"},
    "REMITTANCE_IN": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "pos_int",
                      "source_country": "str"},
    "RULES_UPDATE": {"rules": "rules"},
    "SALARY_CREDIT": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "pos_int",
                      "source": "str"},
    "SESSION_END": {},
    "SESSION_START": {"config": ("obj", CONFIG)},
    "SIM_SWAP": {"customer": ("obj", CUSTOMER)},
    "TRANSFER": {"customer": ("obj", CUSTOMER), "account_id": "str", "amount": "pos_int",
                 "rail": ("enum", RAILS), "device_id": "str", "geo": "str",
                 "counterparty": ("obj", COUNTERPARTY), "memo": "opt_str"},
}


class Invalid(Exception):
    def __init__(self, code):
        self.code = code


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def valid_ts(v):
    if not isinstance(v, str) or not TS_RE.match(v):
        return False
    try:
        datetime.fromisoformat(v)
        return True
    except ValueError:
        return False


def valid_date(v):
    if not isinstance(v, str) or not DATE_RE.match(v):
        return False
    try:
        datetime.strptime(v, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def check_fields(obj, spec):
    # Missing fields are reported before wrong-type fields within the same object.
    for name, kind in spec.items():
        if kind in ("opt_str", "date_or_null"):
            if name not in obj:
                if kind == "date_or_null":
                    raise Invalid("MISSING_FIELD")  # the key itself is required
            continue
        if obj.get(name) is None:
            raise Invalid("MISSING_FIELD")
    for name, kind in spec.items():
        check_value(obj.get(name), kind, name in obj)


def check_value(v, kind, present=True):
    if kind == "str":
        ok = isinstance(v, str)
    elif kind == "opt_str":
        ok = v is None or isinstance(v, str)
    elif kind == "int":
        ok = is_int(v)
    elif kind == "pos_int":
        ok = is_int(v) and v > 0
    elif kind == "nonneg_int":
        ok = is_int(v) and v >= 0
    elif kind == "bool":
        ok = isinstance(v, bool)
    elif kind == "ts":
        ok = valid_ts(v)
    elif kind == "date_or_null":
        ok = v is None or valid_date(v)
    elif kind == "accounts":
        ok = isinstance(v, list)
        if ok:
            for a in v:
                if not isinstance(a, dict):
                    raise Invalid("INVALID_FIELD")
                check_fields(a, {"account_id": "str", "customer_id": "str", "balance": "int"})
    elif kind == "rules":
        ok = isinstance(v, dict)
    elif isinstance(kind, tuple) and kind[0] == "enum":
        ok = isinstance(v, str) and v in kind[1]
    elif isinstance(kind, tuple) and kind[0] == "obj":
        if not isinstance(v, dict):
            raise Invalid("INVALID_FIELD")
        check_fields(v, kind[1])
        ok = True
    else:
        ok = True
    if not ok:
        raise Invalid("INVALID_FIELD")


def validate_event(ev):
    """Static validation of one event (no session knowledge). Raises Invalid."""
    if not isinstance(ev, dict):
        raise Invalid("MALFORMED_JSON")
    for f in ("session_id", "seq", "type", "ts", "received_at"):
        if ev.get(f) is None:
            raise Invalid("MISSING_FIELD")
    if not isinstance(ev["type"], str) or ev["type"] not in TYPES:
        raise Invalid("UNKNOWN_TYPE")
    if not isinstance(ev["session_id"], str):
        raise Invalid("INVALID_FIELD")
    if not is_int(ev["seq"]) or ev["seq"] < 1:
        raise Invalid("INVALID_FIELD")
    spec = TYPES[ev["type"]]
    # Missing fields first, across the whole event, then types.
    check_fields_missing_first(ev, spec)
    if not valid_ts(ev["ts"]) or not valid_ts(ev["received_at"]):
        raise Invalid("INVALID_FIELD")
    if ev["received_at"] < ev["ts"]:
        raise Invalid("INVALID_FIELD")
    if ev["type"] == "SESSION_START" and ev["seq"] != 1:
        raise Invalid("INVALID_FIELD")


def check_fields_missing_first(ev, spec):
    def find_missing(obj, sp):
        for name, kind in sp.items():
            if kind == "opt_str":
                continue
            if kind == "date_or_null":
                if name not in obj:
                    return True
                continue
            v = obj.get(name)
            if v is None:
                return True
            if isinstance(kind, tuple) and kind[0] == "obj" and isinstance(v, dict):
                if find_missing(v, kind[1]):
                    return True
        return False
    if find_missing(ev, spec):
        raise Invalid("MISSING_FIELD")
    check_fields(ev, spec)
