"""Round-trip fuzzer: random compiled rule -> desk-style English -> compiler -> compare."""
import json
import random
import sys

from app.compiler import compile_rule

MAXD = int(sys.argv[3]) if len(sys.argv) > 3 else 3
R = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 7)
OUT4 = "(transfers, MFS cash-outs, card payments or bill payments)"

# fact -> (list of phrasings, value kind)
NUMF = {
    "event.amount": ["the amount", "the amount of this payment"],
    "f.out_count_10m": [f"the number of outgoing payments {OUT4} from this account in the 10 minutes before this one"],
    "f.out_sum_60m": [f"the total amount of outgoing payments {OUT4} from the same account in the 60 minutes before this one"],
    "f.mins_since_sim_swap": ["the minutes since the customer's latest SIM swap"],
    "f.failed_logins_45m": ["the number of the customer's failed logins in the 45 minutes before this event"],
    "txn.hour": ["the hour on a Dhaka clock when this happened"],
    "account.balance": ["what the customer could still spend from the account just before this event"],
    "f.card_count_10m": ["the number of card payments with the same card in the 10 minutes before this one"],
    "f.senders_to_cp_60m": ["the number of different accounts that sent transfers to this payee in the 60 minutes before this one, counting this one"],
    "event.customer.last_active_days": ["the days since the customer was last active before tonight"],
    "txn.amount_pct_of_monthly_avg": ["the amount as a percentage of the customer's average monthly outgoing amount"],
    "f.tr_max_60m": ["the largest transfer from the same account in the 60 minutes before this one"],
    "counterparty.mins_since_beneficiary_add": ["the minutes since this customer last added this payee as a beneficiary"],
}
STRF = {
    "event.memo": ["the memo"],
    "event.merchant.country": ["the merchant's country"],
    "event.counterparty.bank": ["the payee's bank"],
    "f.last_reset_method": ["the method of the customer's latest password reset"],
    "event.geo": ["the city or district where this was made"],
}
ENUMF = {
    "event.rail": (["the rail", "the transfer rail"], ["NPSB", "BEFTN", "RTGS", "INTERNAL"]),
    "event.customer.segment": (["the customer's segment"], ["STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"]),
    "event.entry_mode": (["the entry mode of the card"], ["ONLINE", "POS"]),
}
BOOLF = {
    "counterparty.is_new": ["whether the payee is new to this customer"],
    "counterparty.confirmed_fraud": ["whether the payee has been confirmed as a fraudster"],
    "txn.geo_is_home": ["whether the place is exactly the customer's usual city or district"],
}
WORDS = ["Cash", "invest", "bonus", "লটারি", "GROCERY", "Eastern Bank", "SMS_OTP", "Dhaka", "gift card"]


def num():
    return R.choice([0, 1, 2, 3, 5, 10, 60, 100, 5000, 50000, 120000, -5, 9999999999])


def say_num(fact, v):
    unit = " Taka" if fact in ("event.amount", "account.balance", "f.out_sum_60m", "f.tr_max_60m") and R.random() < .5 else ""
    return f"{v}{unit}"


def leaf():
    k = R.random()
    if k < .45:
        fact = R.choice(list(NUMF))
        op = R.choice(["gte", "lte", "gt", "lt", "eq", "neq", "in", "not_in", "is_missing"])
        ph = R.choice(NUMF[fact])
        if op in ("in", "not_in"):
            vals = [num() for _ in range(R.randint(1, 3))]
            txt = f"{ph} is {'one' if op == 'in' else 'none'} of these: " + ", ".join(str(v) for v in vals)
            return {"fact": fact, "op": op, "value": vals}, txt
        if op == "is_missing":
            return {"fact": fact, "op": op, "value": None}, f"{ph} is missing or null"
        v = num()
        s = say_num(fact, v)
        txt = {"gte": [f"{ph} is {s} or more", f"{ph} is at least {s}"],
               "lte": [f"{ph} is {s} or less", f"{ph} is no more than {s}"],
               "gt": [f"{ph} is more than {s}"], "lt": [f"{ph} is less than {s}"],
               "eq": [f"{ph} is {v}", f"{ph} equals {v}"],
               "neq": [f"{ph} is not equal to {v}", f"{ph} is something other than {v}"]}[op]
        return {"fact": fact, "op": op, "value": v}, R.choice(txt)
    if k < .7:
        fact = R.choice(list(STRF))
        ph = R.choice(STRF[fact])
        op = R.choice(["eq", "neq", "in", "not_in", "contains_any", "is_missing"])
        if op in ("in", "not_in", "contains_any"):
            vals = R.sample(WORDS, R.randint(1, 3))
            lst = ", ".join(f'"{v}"' for v in vals)
            txt = {"in": f"{ph} is one of {lst}", "not_in": f"{ph} is none of these: {lst}",
                   "contains_any": f"{ph} contains any of these, ignoring case: {lst}"}[op]
            return {"fact": fact, "op": op, "value": vals}, txt
        if op == "is_missing":
            return {"fact": fact, "op": op, "value": None}, f"{ph} is missing or null"
        v = R.choice(WORDS)
        return {"fact": fact, "op": op, "value": v}, (f'{ph} is "{v}"' if op == "eq" else f'{ph} is not equal to "{v}"')
    if k < .85:
        fact = R.choice(list(ENUMF))
        phs, vals = ENUMF[fact]
        ph = R.choice(phs)
        op = R.choice(["eq", "neq", "in", "not_in"])
        if op in ("in", "not_in"):
            vs = R.sample(vals, R.randint(1, 2))
            return {"fact": fact, "op": op, "value": vs}, f"{ph} is {'one' if op == 'in' else 'none'} of these: " + ", ".join(f'"{v}"' for v in vs)
        v = R.choice(vals)
        return {"fact": fact, "op": op, "value": v}, (f'{ph} is "{v}"' if op == "eq" else f'{ph} is not equal to "{v}"')
    fact = R.choice(list(BOOLF))
    ph = R.choice(BOOLF[fact])
    v = R.choice([True, False, 1, "true"])
    if isinstance(v, bool):
        return {"fact": fact, "op": "eq", "value": v}, f"{ph} is {'true' if v else 'false'}"
    if v == 1:
        return {"fact": fact, "op": "eq", "value": 1}, f"{ph} equals the number 1"
    return {"fact": fact, "op": "eq", "value": "true"}, f'{ph} equals the string "true"'


def cond(depth):
    if depth >= MAXD or R.random() < .45:
        return leaf()
    k = R.random()
    if k < .15:
        c, t = cond(depth + 1)
        return {"not": c}, f"it is not the case that {t}"
    kind = "all" if k < .6 else "any"
    n = R.choice([2, 2, 3])
    kids = [cond(depth + 1) for _ in range(n)]
    cs = [c for c, _ in kids]
    ts = [t for _, t in kids]
    if n == 2 and R.random() < .5:
        txt = (f"both {ts[0]} and {ts[1]}" if kind == "all" else f"either {ts[0]} or {ts[1]}")
    else:
        head = R.choice(["all of these", f"{['', '', 'two', 'three'][n]} things"]) if kind == "all" else "any one of these"
        if head.startswith(" "):
            head = "all of these"
        txt = f"{head}: " + ", ".join(ts[:-1]) + (", and " if kind == "all" else ", or ") + ts[-1]
    return {kind: cs}, txt


def flat(c):
    for k in ("all", "any"):
        if k in c:
            kids = []
            for x in (flat(y) for y in c[k]):
                kids.extend(x[k] if isinstance(x, dict) and k in x else [x])  # associativity
            return kids[0] if len(kids) == 1 else {k: kids}
    if "not" in c:
        return {"not": flat(c["not"])}
    return c


def outcome():
    d = R.choice(["APPROVE", "HOLD", "DECLINE"])
    reason = R.choice(["ACCOUNT_TAKEOVER", "MULE_ACTIVITY", "SOCIAL_ENGINEERING_SCAM", "CARD_TESTING", "DORMANT_REACTIVATION", "NONE"])
    freeze = d == "DECLINE" and R.random() < .4
    stop = R.random() < .5
    verb = {"APPROVE": "approve it", "HOLD": R.choice(["hold it", "hold it for the analysts"]), "DECLINE": "decline it"}[d]
    rs = {"ACCOUNT_TAKEOVER": "as an account takeover", "MULE_ACTIVITY": "as mule activity",
          "SOCIAL_ENGINEERING_SCAM": "as a social engineering scam", "CARD_TESTING": "as card testing",
          "DORMANT_REACTIVATION": "as a dormant reactivation", "NONE": "with no fraud reason"}[reason]
    st = "don't check any further rules" if stop else "keep checking the rest"
    return (d, reason, freeze, stop), verb, rs, st


def sentence(ctext):
    o, verb, rs, st = outcome()
    fz = ", freeze the account," if o[2] else ""
    form = R.random()
    if form < .5:
        txt = f"If {ctext}, then {verb} {rs}{fz} and {st}."
    elif form < .8:
        txt = f"{verb.capitalize()} {rs}{' and freeze the account' if o[2] else ''} when {ctext}. Once that matches, {st}."
    else:
        txt = f"When {ctext}, {verb} {rs}{fz} and {st}."
    return o, txt


bad = 0
N = int(sys.argv[2]) if len(sys.argv) > 2 else 400
for i in range(N):
    c, t = cond(0)
    o, txt = sentence(t)
    try:
        r = compile_rule(txt)
        got = (r["when"], (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"], r["stop"]))
    except Exception as e:
        got = (f"ERR {e}", None)
    if isinstance(got[0], dict):
        got = (flat(got[0]), got[1])
    if got != (flat(c), o):
        bad += 1
        if bad <= 6:
            print("TEXT:", txt)
            print("  exp:", json.dumps(flat(c), ensure_ascii=False), o)
            print("  got:", json.dumps(got[0], ensure_ascii=False), got[1])
print(f"fuzz: {N - bad}/{N} exact")
