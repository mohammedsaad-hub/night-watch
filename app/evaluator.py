"""Evaluates compiled conditions exactly as Rule Language sections 1.3-1.4 define."""
import unicodedata

from .features import MISSING


def jtype(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "num"
    if isinstance(v, str):
        return "str"
    if v is None:
        return "null"
    return "other"


def _norm(s):
    return unicodedata.normalize("NFC", s).lower()


def leaf(fact_val, op, value):
    if op == "is_missing":
        return fact_val is MISSING or fact_val is None
    if fact_val is MISSING or fact_val is None:
        return False
    ft = jtype(fact_val)
    if op in ("eq", "neq"):
        if jtype(value) != ft:
            return False
        return (fact_val == value) if op == "eq" else (fact_val != value)
    if op in ("gt", "gte", "lt", "lte"):
        if ft != "num" or jtype(value) != "num":
            return False
        return {"gt": fact_val > value, "gte": fact_val >= value,
                "lt": fact_val < value, "lte": fact_val <= value}[op]
    if op in ("in", "not_in"):
        if not isinstance(value, list) or ft not in ("num", "str", "bool"):
            return False
        hit = any(jtype(x) == ft and x == fact_val for x in value)
        return hit if op == "in" else not hit
    if op == "contains_any":
        if ft != "str" or not isinstance(value, list):
            return False
        s = _norm(fact_val)
        return any(isinstance(x, str) and _norm(x) in s for x in value)
    return False


def evaluate(cond, get):
    """get(fact_name) -> value or MISSING (memoised by caller)."""
    if "all" in cond:
        return all(evaluate(c, get) for c in cond["all"])
    if "any" in cond:
        return any(evaluate(c, get) for c in cond["any"])
    if "not" in cond:
        return not evaluate(cond["not"], get)
    return leaf(get(cond["fact"]), cond["op"], cond.get("value"))


def facts_read(cond, out):
    if "all" in cond:
        for c in cond["all"]:
            facts_read(c, out)
    elif "any" in cond:
        for c in cond["any"]:
            facts_read(c, out)
    elif "not" in cond:
        facts_read(cond["not"], out)
    else:
        if cond["fact"] not in out:
            out.append(cond["fact"])
    return out
