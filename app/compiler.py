"""Deterministic compiler: spoken English rule text -> exact rule (Rule Language 1.7 conventions).

Pipeline: split outcome from condition -> protect quoted values -> parse the condition
structure (both/either/all of these/any one of these/N things/not) -> map each leaf phrase
to one keyword of the table by its attributes (kind, event types, key, window, inclusion,
filter) -> parse the comparator and value.
"""
import re

from .features import FEATURES

# ---------------------------------------------------------------- outcome
REASONS = [
    ("account takeover", "ACCOUNT_TAKEOVER"), ("mule activity", "MULE_ACTIVITY"),
    ("social engineering scam", "SOCIAL_ENGINEERING_SCAM"), ("card testing", "CARD_TESTING"),
    ("dormant reactivation", "DORMANT_REACTIVATION"), ("no fraud reason", "NONE"),
]
DECISION_RE = re.compile(r"\b(approve|hold|decline)\b(?:\s+(?:it|this|the (?:event|payment|transaction|transfer)))?"
                         r"(?=\s+(?:it\b|this\b|the (?:event|payment|transaction|transfer)\b|for the analysts|as\b|with no)|"
                         r"\s*[,.;]|\s+and\b|\s*$)")
DECISION_LOOSE_RE = re.compile(r"\b(approve|hold|decline)\b(?:\s+(?:it|this))?")
STOP_RE = re.compile(r"(?:,|;)?\s*(?:and\s+|then\s+)?(?:don't|do not|never)\s+check\s+any\s+further\s+rules|"
                     r"(?:,|;)?\s*(?:and\s+|then\s+)?keep\s+checking\s+the\s+rest(?:\s+of\s+the\s+rules)?")
FREEZE_RE = re.compile(r"(?:,|;)?\s*(?:and\s+|then\s+)?freez(?:e|ing)\s+the\s+account")
REASON_RE = re.compile(r"\s*(?:as\s+(?:an?\s+)?)?(account takeover|mule activity|social engineering scam|"
                       r"card testing|dormant reactivation)|\s*with\s+no\s+fraud\s+reason")


class CompileError(Exception):
    pass


def normalize(text):
    t = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = t.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", t).strip()


def protect_quotes(t):
    quotes = []

    def rep(m):
        quotes.append(m.group(1))
        return f" qq{len(quotes) - 1}qq "
    t = re.sub(r'"([^"]*)"', rep, t)
    return re.sub(r"\s+", " ", t).strip(), quotes


def compile_rule(text):
    t = normalize(text)
    t, quotes = protect_quotes(t)
    low = t.lower()

    m = DECISION_RE.search(low) or DECISION_LOOSE_RE.search(low)
    if m is None:
        raise CompileError("no decision")
    decision = m.group(1).upper()
    reason = None
    for phrase, code in REASONS:
        if phrase in low:
            reason = code
            break
    if reason is None:
        raise CompileError("no reason")
    freeze = bool(re.search(r"\bfreez", low))
    if re.search(r"further rules", low):
        stop = True
    elif re.search(r"keep checking|check the rest|checking the rest", low):
        stop = False
    else:
        raise CompileError("no stop")

    cond_text = extract_condition(low, m)
    when = parse_condition(cond_text, quotes)
    return {"when": when, "then": {"decision": decision, "reason": reason, "freeze": freeze and decision == "DECLINE"},
            "stop": stop}


def extract_condition(low, m):
    # Drop outcome-only sentences (e.g. "Once that matches, don't check any further rules.").
    sentences = re.split(r"(?<=[.;])\s+", low)
    keep = []
    for s in sentences:
        bare = STOP_RE.sub(" ", s)
        bare = FREEZE_RE.sub(" ", bare)
        bare = re.sub(r"\b(once|when|if) (that|this|it|the rule) (matches|applies|fires|holds)\b", " ", bare)
        bare = re.sub(r"\b(and|then|also|in that case|otherwise)\b", " ", bare)
        if re.sub(r"[\s.,;:]+", "", bare) == "":
            continue
        keep.append(s)
    s = " ".join(keep)
    md = DECISION_RE.search(s) or DECISION_LOOSE_RE.search(s)
    if md is None:
        raise CompileError("decision lost")
    before = s[:md.start()]
    after = s[md.end():]
    lead = re.match(r"\s*(if|when|whenever|in case|should|where)\b", before)
    if lead and re.search(r"\w", before[lead.end():]):
        cond = before[lead.end():]
        cond = re.sub(r"\b(put|place|send|mark|treat|flag)\s+(it|this|the (?:event|payment|transaction|transfer))\s*(on|for|as)?\s*$", "", cond.strip())
        cond = re.sub(r"[,;]?\s*(then)?\s*$", "", cond.strip())
    else:
        # Outcome first: "... decline it as X and freeze the account when/if <cond>"
        mw = re.search(r"\b(when|whenever|if|in case)\b", after)
        if not mw:
            raise CompileError("no condition")
        cond = after[mw.end():]
        cond = STOP_RE.sub(" ", cond)
        cond = FREEZE_RE.sub(" ", cond)
    cond = STOP_RE.sub(" ", cond)
    cond = re.sub(r"\s+", " ", cond).strip(" .,;:")
    return cond


# ---------------------------------------------------------------- structure
NUM_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}

# Event-kind lists that contain "and"/"or" are protected before splitting.
KIND = (r"(?:an?\s+|the\s+)?(?:transfers?|mfs cash-?outs?|cash-?outs?|card payments?|bill payments?|logins?|log-?ins?|"
        r"logged in|made (?:a\s+)?transfers?|sent (?:a\s+)?transfers?|tried to log in)")
KIND_LIST_RE = re.compile(KIND + r"(?:\s*(?:,\s*or|,\s*and|,|\bor\b|\band\b)\s*" + KIND + r")+")
COMPARATOR_HINT = re.compile(
    r"\b(or more|or less|at least|no more than|at most|more than|less than|fewer than|equals?|equal to|"
    r"is|are|was|were|has|have|had|contains?|one of|none of|missing|true|false|null|made|sent|did|"
    r"used|it's|it is|exactly|other than|swapped|changed|reset|failed|logged|added|paid)\b")


def clean(s):
    s = s.strip(" ,;:.")
    s = re.sub(r"^(and|or|also|then|that|where|while)\s+", "", s)
    s = re.sub(r"^on top of (both|all|each|any) of (those|these|them)[,]?\s*", "", s)
    s = re.sub(r"^(on top of that|in addition|additionally|as well)[,]?\s*", "", s)
    return s.strip(" ,;:.")


def split_top(s, conj):
    """Split s on the connective conj ('and'/'or') at depth 0 (both..and / either..or nesting)."""
    tokens = re.split(r"(\s+|,|;|:)", s)
    parts, cur = [], []
    need_and = need_or = 0
    for tok in tokens:
        w = tok.strip().lower()
        if w == "both":
            need_and += 1
        elif w == "either":
            need_or += 1
        elif w == "and":
            if need_and:
                need_and -= 1
            elif conj == "and":
                parts.append("".join(cur))
                cur = []
                continue
        elif w == "or":
            if need_or:
                need_or -= 1
            elif conj == "or":
                parts.append("".join(cur))
                cur = []
                continue
        cur.append(tok)
    parts.append("".join(cur))
    parts = [clean(p) for p in parts]
    return [p for p in parts if p]


def split_list(s, n=None):
    """Items of a spoken list 'a, b, and c' / 'a; b; or c'. A nested list inside it ends at its own
    closing conjunction ('..., or c' for any one of these, '..., and c' for all of these) or after
    its stated count ('three things: ...')."""
    raw = [r for r in re.split(r"\s*[;,]\s*", s)]
    items = []  # (conj, text)
    for r in raw:
        mc = re.match(r"\s*(and|or)\s+(.*)$", r)
        conj, txt = (mc.group(1), mc.group(2)) if mc else (None, r)
        txt = clean(txt)
        if not txt:
            continue
        # value-list continuation ("3", "and \"B\"", "50000 or ...") belongs to the previous item
        if items and (not is_leafy(txt) or re.fullmatch(r"(qq\d+qq|[\w+-]+)", txt)
                      or re.match(r"(qq\d+qq|-?\d+)(\s|$)", txt)):
            pc, pt = items[-1]
            items[-1] = (pc, pt + ", " + (conj + " " if conj else "") + txt)
            continue
        items.append((conj, txt))
    out = []
    i = 0
    while i < len(items):
        conj, txt = items[i]
        mh = NESTED_HEADER.search(txt)
        if mh:
            head = txt[: txt.index(":", mh.start())]
            inner_any = bool(re.search(r"\b(any|at least one|either)\b", head))
            mcount = re.search(r"\b(\w+) (things|conditions)\b", head)
            k = None
            if mcount:
                w = mcount.group(1)
                k = NUM_WORDS.get(w, int(w) if w.isdigit() else None)
            want = "or" if inner_any else "and"
            j = i
            if k:
                j = min(i + k - 1, len(items) - 1)
            else:
                j = len(items) - 1
                for q in range(i + 1, len(items)):
                    if items[q][0] == want:
                        j = q
                        break
            parts = [txt] + [((c + " ") if c else "") + t for c, t in items[i + 1:j + 1]]
            out.append(", ".join(parts))
            i = j + 1
            continue
        out.append(txt)
        i += 1
    return out


NESTED_HEADER = re.compile(r"(?<!contains )(?<!contain )\b(all|any one|any|at least one|each|every|either one) of "
                           r"(these|the following)\b[^:]*:|\b\w+ (things|conditions)\b[^:]*:")



def is_leafy(p):
    return bool(COMPARATOR_HINT.search(p)) or bool(re.match(r"(both|either|all|any|it is not|it's not)\b", p))


def merge_fragments(parts, joiner=", "):
    out = []
    for p in parts:
        if out and (not is_leafy(p) or re.fullmatch(r"(qq\d+qq|[\w+-]+)", p.strip())
                    or re.match(r"(qq\d+qq|-?\d+)(\s|$)", p.strip())):
            out[-1] = out[-1] + joiner + p
        else:
            out.append(p)
    return out


def flatten(c):
    for k in ("all", "any"):
        if k in c:
            kids = [flatten(x) for x in c[k]]
            if len(kids) == 1:
                return kids[0]
            return {k: kids}
    if "not" in c:
        return {"not": flatten(c["not"])}
    return c


def parse_condition(s, quotes):
    kinds = []

    def prot(m):
        kinds.append(m.group(0))
        return f" kk{len(kinds) - 1}kk "
    s = KIND_LIST_RE.sub(prot, s)
    s = re.sub(r"\bor (more|less|fewer|older|above|below)\b", r"or_\1", s)
    s = re.sub(r"\bmissing or null\b", "missing_or_null", s)
    s = re.sub(r"\bcity or district\b", "city_or_district", s)
    s = re.sub(r",\s*((?:not counting|counting|including|not including|excluding|without counting) (?:this|the current) "
               r"(?:one|event|payment|transfer)|(?:this|the current) one (?:also )?(?:included|counted|counts))\s*(,?)",
               lambda m: " " + m.group(1).replace(" ", "_") + " ", s)
    s = re.sub(r"\bdistrict or city\b", "city_or_district", s)
    s = re.sub(r"\bnull or missing\b", "missing_or_null", s)
    s = re.sub(r"\s+", " ", s)
    return flatten(_parse(clean(s), quotes, kinds))


def _parse(s, quotes, kinds):
    s = clean(s)
    if not s:
        return {"all": []}
    mnot = re.match(r"(it is|it's) not the case that\s+(.*)$", s)
    if mnot:
        return {"not": _parse(mnot.group(2), quotes, kinds)}
    # empty groups
    if re.search(r"(all|none|any) of an empty (list|group) of conditions", s):
        if re.search(r"always true", s) or s.startswith("all"):
            return {"all": []}
        return {"any": []}
    mlist = re.match(r"(?:(any one|any|at least one|one|either one|all|each|every one|every)\s+of\s+)?"
                     r"(?:these|the following)?\s*(?:(\w+)\s+)?(things|conditions|of these|checks)?"
                     r"[^:]{0,40}?:\s*(.*)$", s)
    if mlist and (mlist.group(3) or re.match(r"(any one|any|at least one|all|each|every)\s+of\s+(these|the following)", s)):
        head = s[: s.index(":")]
        body = mlist.group(4)
        cnt = mlist.group(2)
        cnt = NUM_WORDS.get(cnt, int(cnt) if cnt and cnt.isdigit() else None) if cnt else None
        items = split_list(body, cnt)
        # the last item usually carries "and"/"or"
        items = [clean(i) for i in items]
        kids = [_parse(i, quotes, kinds) for i in items]
        if re.search(r"\b(any|at least one|either|one of)\b", head):
            return {"any": kids}
        return {"all": kids}
    if s.startswith("both "):
        parts = split_top(s[5:], "and")
        parts = merge_fragments(parts, " and ")
        if len(parts) >= 2:
            return {"all": [_parse(p, quotes, kinds) for p in parts]}
    if s.startswith("either "):
        parts = split_top(s[7:], "or")
        parts = merge_fragments(parts, " or ")
        if len(parts) >= 2:
            return {"any": [_parse(p, quotes, kinds) for p in parts]}
    for conj in ("and", "or"):
        parts = split_top(s, conj)
        parts = merge_fragments(parts, f" {conj} ")
        if len(parts) >= 2:
            key = "all" if conj == "and" else "any"
            return {key: [_parse(p, quotes, kinds) for p in parts]}
    try:
        return parse_leaf(s, quotes, kinds)
    except CompileError:
        # Unmappable phrase: treat as an undefined fact (reads as missing) and keep the rest of the rule.
        return {"fact": "unknown." + re.sub(r"\W+", "_", unprotect(s, kinds))[:40], "op": "eq", "value": None}


# ---------------------------------------------------------------- leaves
def unprotect(s, kinds):
    s = re.sub(r"kk(\d+)kk", lambda m: kinds[int(m.group(1))], s)
    s = s.replace("missing_or_null", "missing or null").replace("city_or_district", "city or district")
    s = re.sub(r"\b(not_counting|counting|including|not_including|excluding|without_counting|this_one|the_current)_\w+",
               lambda m: m.group(0).replace("_", " "), s)
    return re.sub(r"\bor_(\w+)", r"or \1", s)


RAILS = {"npsb": "NPSB", "beftn": "BEFTN", "rtgs": "RTGS", "internal": "INTERNAL"}
SEGMENTS = [("expat famil", "EXPAT_FAMILY"), ("student", "STUDENT"), ("salaried", "SALARIED"),
            ("business", "BUSINESS"), ("elderly", "ELDERLY"), ("general", "GENERAL")]
ENTRY = [("online", "ONLINE"), ("pos", "POS"), ("point of sale", "POS"), ("point-of-sale", "POS")]
TYPE_NAMES = [("analyst verdict", "ANALYST_VERDICT"), ("beneficiary add", "BENEFICIARY_ADD"),
              ("bill payment", "BILL_PAY"), ("card payment", "CARD_TXN"), ("device change", "DEVICE_CHANGE"),
              ("mfs cash-out", "MFS_CASHOUT"), ("cash-out", "MFS_CASHOUT"), ("password reset", "PASSWORD_RESET"),
              ("incoming remittance", "REMITTANCE_IN"), ("remittance", "REMITTANCE_IN"),
              ("salary credit", "SALARY_CREDIT"), ("sim swap", "SIM_SWAP"), ("transfer", "TRANSFER"),
              ("login", "LOGIN")]


def kinds_in(text):
    t = text
    types = set()
    if re.search(r"outgoing payments?|payments? out\b", t):
        types |= {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"}
    if re.search(r"\btransfers?\b", t):
        types.add("TRANSFER")
    if re.search(r"cash-?outs?|cash out|cashed out", t):
        types.add("MFS_CASHOUT")
    if re.search(r"card payments?|card transactions?|card (was )?used|paid by card|card charges?|charges? on", t):
        types.add("CARD_TXN")
    if re.search(r"bill payments?|bills?\b|paid bills?", t):
        types.add("BILL_PAY")
    if re.search(r"log ?-?ins?\b|logged in|log in|sign(ed)? in", t):
        types.add("LOGIN")
    return types


VALUE_NUM = r"(-?\d+)"


def parse_value_token(v, quotes):
    v = v.strip(" ,.;:")
    mq = re.fullmatch(r"(?:the string\s+)?qq(\d+)qq", v)
    if mq:
        return quotes[int(mq.group(1))]
    mn = re.fullmatch(r"(?:the number\s+)?" + VALUE_NUM + r"(?:\s+(?:taka|minutes?|days?|percent|%|times?))?", v)
    if mn:
        return int(mn.group(1))
    if v in ("true", "false"):
        return v == "true"
    if v == "null":
        return None
    for k, val in RAILS.items():
        if re.search(r"\b" + k + r"\b", v):
            return val
    for k, val in SEGMENTS:
        if k in v:
            return val
    mb = re.search(r"(18-25|26-35|36-45|46-59|60\+)", v)
    if mb:
        return mb.group(1)
    if re.search(r"60 or (more|older|above)", v):
        return "60+"
    for k, val in ENTRY:
        if re.search(r"\b" + k + r"\b", v):
            return val
    if "fraud" in v:
        return "FRAUD"
    if "legit" in v:
        return "LEGIT"
    for k, val in TYPE_NAMES:
        if k in v:
            return val
    raise CompileError(f"bad value {v!r}")


def parse_list_values(body, quotes):
    body = body.strip(" .,:;")
    if re.search(r"empty list", body):
        return []
    body = re.sub(r"^(these|the following|the values?)\s*:?\s*", "", body)
    items = re.split(r"\s*,\s*(?:or\s+|and\s+)?|\s+or\s+|\s+and\s+", body)
    return [parse_value_token(i, quotes) for i in items if i.strip()]


def parse_leaf(s, quotes, kinds):
    s = clean(s)
    full = unprotect(s, kinds)
    # ---- comparator
    op = value = None
    fact_text = full
    m = re.search(r"\bis missing or null\b|\bis missing\b|\bis null or missing\b", full)
    if m:
        op, fact_text = "is_missing", full[:m.start()]
    if op is None:
        m = re.search(r"\bcontains? any of (?:these|the following)?,?\s*(?:ignoring case)?\s*:?\s*(.*)$", full)
        if m:
            op, value, fact_text = "contains_any", parse_list_values(m.group(1), quotes), full[:m.start()]
    if op is None:
        m = re.search(r"\b(?:is |are |was )?(none|one) of\s+(.*)$", full)
        if m and (re.search(r"qq\d+qq|empty list|\d|true|false", m.group(2)) or True):
            op = "not_in" if m.group(1) == "none" else "in"
            fact_text = full[:m.start()]
            value = parse_list_values(m.group(2), quotes)
    if op is None:
        m = re.search(r"\b(?:is not equal to|is something other than|does not equal|is other than|is not)\s+(.*)$", full)
        if m and re.fullmatch(r"\s*(the number -?\d+|the string qq\d+qq|qq\d+qq|-?\d+[\w ]*|true|false|null|[\w+-]+)\s*",
                              m.group(1)):
            op, fact_text = "neq", full[:m.start()]
            value = parse_value_token(m.group(1), quotes)
    if op is None:
        # Pick the LAST comparator in the leaf: earlier ones belong to filters ("of at least 10000 Taka").
        cands = []
        for pat, o in ((r"\bno more than\s+(?:the number\s+)?" + VALUE_NUM, "lte"),
                       (r"\bat most\s+(?:the number\s+)?" + VALUE_NUM, "lte"),
                       (r"\bat least\s+(?:the number\s+)?" + VALUE_NUM, "gte"),
                       (r"\bmore than\s+(?:the number\s+)?" + VALUE_NUM, "gt"),
                       (r"\b(?:less|fewer) than\s+(?:the number\s+)?" + VALUE_NUM, "lt")):
            for m in re.finditer(pat, full):
                if o == "gt" and re.search(r"\bno\s+$", full[:m.start()]):
                    continue
                kept = re.sub(r"\b(no more than|at most|at least|more than|less than|fewer than)\s+(the number\s+)?-?\d+",
                              " NUM ", m.group(0))
                cands.append((m.start(), o, int(m.group(1)), full[:m.start()] + " " + kept + " " + full[m.end():]))
        for mo in re.finditer(r"\bor (more|less|fewer)\b", full):
            nums = list(re.finditer(r"(?:the number\s+)?(-?\d+)", full[:mo.start()]))
            if nums:
                n = nums[-1]
                o = "gte" if mo.group(1) == "more" else "lte"
                cands.append((mo.start(), o, int(n.group(1)),
                              full[:n.start()] + " NUM " + full[n.end():mo.start()] + " " + full[mo.end():]))
        if cands:
            _, op, value, fact_text = max(cands, key=lambda c: c[0])
    if op is None:
        m = re.search(r"\b(?:equals|is equal to|is exactly|equal to|is|was|are)\s+(the number -?\d+|the string qq\d+qq|"
                      r"qq\d+qq|-?\d+|true|false|null)\b(.*)$", full)
        if m:
            op, value, fact_text = "eq", parse_value_token(m.group(1), quotes), full[:m.start()] + " " + m.group(2)
    if op is None:
        m = re.search(r"(qq\d+qq)\s*$", full)
        if m:
            op, value, fact_text = "eq", parse_value_token(m.group(1), quotes), full[:m.start()]
    fact = resolve_fact(fact_text, full, op, value, quotes)
    if isinstance(fact, tuple):  # (fact, op, value) from an implicit phrase
        return {"fact": fact[0], "op": fact[1], "value": fact[2]}
    if op is None:
        raise CompileError(f"no comparator in {full!r}")
    return {"fact": fact, "op": op, "value": value}


# ---------------------------------------------------------------- fact resolution
def window_of(t):
    m = re.search(r"(?:in|within|during|over)\s+the\s+(?:last\s+|past\s+|previous\s+)?(\d+)\s+minutes?(?:\s+(?:before|leading|prior|up to))?", t)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)\s+minutes?\s+(?:before|prior to|leading up to)", t)
    if m:
        return int(m.group(1))
    return None


def key_of(t):
    if re.search(r"\b(same|this|that|the) (payee|receiving|recipient|destination)|payee'?s? account|to this payee|"
                 r"to the same (payee|account)|into (this|the same) payee|sent to (it|this account)|"
                 r"different (sending )?accounts|different senders|senders?\b|payers?\b", t):
        return "payee"
    if re.search(r"\b(same|this|that|the) card\b", t):
        return "card"
    if re.search(r"\b(same|this|that|the) device\b|\bdevice\b", t):
        return "device"
    if re.search(r"\b(same|this|that|the) account\b|\bthis account\b|from the account|account has|account already", t):
        return "account"
    if re.search(r"\bcustomer\b|\bthey\b|\bthis person\b|\bthe person\b|\btheir\b", t):
        return "customer"
    return None


def inc_of(t):
    if re.search(r"(not counting|excluding|without counting|other than|not including) (this|the current)|"
                 r"this one (not|isn't|is not) (counted|included)|(does not|doesn't) count|not counted", t):
        return False
    if re.search(r"(including|counting|together with|along with|plus) (this|the current)|this one (included|counted|counts)|"
                 r"current (one|event|payment|transfer|cash-?out|card payment) (also )?(included|counted|counts)|"
                 r"(this|the current) (one|event|payment|transfer|cash-?out) (also )?counts|inclusive", t):
        return True
    if re.search(r"(not counting|excluding|without counting|other than) (this|the current)|"
                 r"this one (not|isn't|is not) (counted|included)|(does not|doesn't) count", t):
        return False
    return None


def kind_of(t):
    if re.search(r"\bmemo\b|\bnote\b|wrote", t):
        return "last"
    if re.search(r"\bmethod\b|how (the|their) password was reset|reset (by|via|through)|was reset by|"
                 r"reset\b.*\b(done|made|performed|carried out) (by|via|through|using)", t) \
            and re.search(r"latest|\blast\b|most recent|earlier|previous|prior", t):
        return "last"
    if re.search(r"\bnew device (id|identifier)\b|device (they|the customer) (moved|changed|switched) to|"
                 r"moved (their|the) account to|(switched|changed|moved) to\b|new device\b.*(latest|last|most recent)|"
                 r"device (it was|they) moved to|which device|the device after", t):
        return "last"
    if re.search(r"\b(largest|biggest|highest|maximum|max|single largest|largest single)\b", t):
        return "max"
    if re.search(r"\b(different|distinct|unique|separate)\b", t):
        return "distinct"
    if re.search(r"\b(total|sum|add(ed)? up|combined|altogether|in all|worth)\b", t):
        return "sum"
    if re.search(r"minutes? ago|minutes? since|minutes? (have|had) passed|minutes? (have|had) gone by|"
                 r"minutes? (have|had) elapsed|how long ago|since (the|their|its) (latest|last|most recent)", t):
        return "since"
    if re.search(r"\b(number of|how many|times?|count)\b|\bmade\b|\bsent\b|\bfailed\b|\bany\b|\bor more\b|"
                 r"\bat least\b|\bpayments?\b|\btransfers\b|\bcash-?outs\b|\blogins\b", t):
        return "count"
    return None


def feature_attrs(t):
    """Attributes of a history feature described by phrase t."""
    kind = kind_of(t)
    types = kinds_in(t)
    special = set()
    if re.search(r"sim\b.*swap|swap.*\bsim|sim card was replaced|sim was replaced|new sim", t):
        types = {"SIM_SWAP"}
    elif re.search(r"password (was |had been )?reset|reset (their|the) password|password reset|reset method|"
                   r"method .*reset|(latest|last|most recent) reset", t):
        types = {"PASSWORD_RESET"}
    elif re.search(r"device change|changed (their |the )?device|moved (the|their) account|switched devices?|"
                   r"new device|changed devices|device was changed", t):
        types = {"DEVICE_CHANGE"}
    filt = None
    if "LOGIN" in types or re.search(r"fail(ed|ure)? to log|unsuccessful|failed log", t):
        if re.search(r"fail|unsuccessful|did not work|didn't work|wrong", t):
            filt = "fail"
            types = {"LOGIN"}
        elif re.search(r"succe(ss|ed)|worked|logged in successfully", t):
            filt = "ok"
            types = types or {"LOGIN"}
    if re.search(r"(of|for|worth)\s+(at least\s+)?10000( taka)?( or more)?|10000 taka or more|at least 10000", t):
        filt = "big"
    if re.search(r"(of|for|worth)\s+(at most\s+|no more than\s+)?100( taka)?( or less)?\b|100 taka or less|at most 100\b", t):
        filt = "small"
    if re.search(r"never paid before|new payees?|not paid before|first[- ]time payees?|has never paid|no first[- ]paid|"
                 r"never been paid|first[- ]paid date (is )?(missing|null|empty)|without a first[- ]paid|"
                 r"payees? (they|the customer|this customer) (had )?never paid", t) and "TRANSFER" in types:
        filt = filt or "newpayee"
    return kind, types, special, filt


FILTERS = {}


def _feature_filter_name(spec):
    f = spec["filt"]
    if f is None:
        return None
    return {"_fail": "fail", "_ok": "ok", "_big": "big", "_small": "small", "_new_payee": "newpayee"}[f.__name__]


def _distinct_field(name):
    return {"f.agents_90m": "agent", "f.cp_senders_30m": "account", "f.dev_people_60m": "customer",
            "f.devices_60m": "device", "f.payers_60m": "account", "f.senders_15m": "account",
            "f.senders_to_cp_60m": "account"}.get(name)


def _last_field(name):
    return {"f.last_memo": "memo", "f.last_out_memo": "memo", "f.last_reset_method": "method",
            "f.new_device": "device"}.get(name)


def match_feature(t):
    kind, types, _, filt = feature_attrs(t)
    if kind is None or not types:
        return None
    window = window_of(t)
    key = key_of(t)
    inc = inc_of(t)
    if kind == "distinct":
        if re.search(r"\bagents?\b", t):
            dfield = "agent"
        elif re.search(r"\bdevices?\b", t) and not re.search(r"(same|this|the) device", t):
            dfield = "device"
        elif re.search(r"\b(customers?|people|persons?|users?)\b", t) and re.search(r"device", t):
            dfield = "customer"
        else:
            dfield = "account"
    cands = []
    for name, spec in FEATURES.items():
        if spec["kind"] != kind:
            continue
        if spec["types"] != types:
            continue
        if (spec["window"] or None) != window:
            continue
        if _feature_filter_name(spec) != filt:
            continue
        if kind == "distinct" and _distinct_field(name) != dfield:
            continue
        if kind == "last":
            lf = _last_field(name)
            want = "memo" if re.search(r"memo|note|wrote", t) else ("method" if re.search(r"method|reset", t) else "device")
            if lf != want:
                continue
        cands.append(name)
    if not cands and kind in ("sum", "count", "max") and types:
        for name, spec in FEATURES.items():
            if spec["kind"] == kind and spec["types"] > types and (spec["window"] or None) == window \
                    and _feature_filter_name(spec) == filt and (key is None or spec["key"] == key) \
                    and not (spec["types"] - types - {"LOGIN"}):
                cands.append(name)
    if not cands:
        return "unknown." + re.sub(r"\W+", "_", t)[:40]
    if len(cands) > 1 and inc is not None:
        c2 = [c for c in cands if FEATURES[c]["inc"] == inc]
        cands = c2 or cands
    if len(cands) > 1 and key is not None:
        c2 = [c for c in cands if FEATURES[c]["key"] == key]
        cands = c2 or cands
    if len(cands) > 1:
        c2 = [c for c in cands if not FEATURES[c]["inc"]]
        cands = c2 or cands
    if inc is not None and FEATURES[cands[0]]["inc"] != inc:
        return "unknown." + re.sub(r"\W+", "_", t)[:40]
    return cands[0]


def resolve_fact(ft, full, op, value, quotes):
    t = ft.lower()
    f = full.lower()
    # ---- implicit boolean phrases (no explicit comparator)
    if op is None:
        neg = bool(re.search(r"\b(not|never|isn't|wasn't|hasn't|no)\b", f))
        if re.search(r"never paid|not paid .* before|new payee|payee is new|first time .* pa(y|id)|"
                     r"has never sent|never sent money|never been paid", f):
            return ("counterparty.is_new", "eq", True)
        if re.search(r"paid (them|this payee|the payee|it) before|known payee|has paid .* before|existing payee", f):
            return ("counterparty.is_new", "eq", False)
        if re.search(r"confirmed .*fraud|fraudster", f):
            return ("counterparty.confirmed_fraud", "eq", not neg)
        if re.search(r"home|usual (city|district|place)", f) and re.search(r"\bgeo|made|place|city|district|from|in\b", f):
            if re.search(r"outside|away from|\bnot\b|n't\b|other than|somewhere other|elsewhere|different", f):
                return ("txn.geo_is_home", "eq", False)
            return ("txn.geo_is_home", "eq", True)
        if re.search(r"login (worked|succeeded|was successful)|logged in successfully|succe", f) and "login" in f:
            return ("event.success", "eq", not neg)
        # enum equalities said in plain words
        for k, v in RAILS.items():
            if re.search(r"\b" + k + r"\b", f) and re.search(r"sent|rail|by|over|via|using|through|transfer", f):
                return ("event.rail", "eq", v)
        for k, v in SEGMENTS:
            if k in f and re.search(r"customer|segment|account|is an?|they", f):
                return ("event.customer.segment", "eq", v)
        mb = re.search(r"aged (18-25|26-35|36-45|46-59)|age band (is )?(18-25|26-35|36-45|46-59|60\+)", f)
        if mb:
            return ("event.customer.age_band", "eq", mb.group(1) or mb.group(3))
        for k, v in ENTRY:
            if re.search(r"\b" + k + r"\b", f):
                return ("event.entry_mode", "eq", v)
        mv = re.search(r"verdict (is|was|says) (fraud|legit)", f)
        if mv:
            return ("event.verdict", "eq", mv.group(2).upper())
        raise CompileError(f"cannot resolve {full!r}")
    # age band with gte phrasing: "aged 60 or more" -> 60+
    if re.search(r"\baged?\b|age band", t + " " + f) and op in ("gte",) and value == 60 and "age" in f:
        return ("event.customer.age_band", "eq", "60+")
    if window_of(t) is not None:
        feat = match_feature(t)
        if feat is not None and not feat.startswith("unknown."):
            return feat
    if (isinstance(value, bool) or re.match(r"\s*whether\b", t)) and re.search(r"(usual|home) (city|district|place|geo|town)", t):
        return "txn.geo_is_home"
    # ---- built-in facts
    if re.search(r"could still spend|available balance|balance|can still spend|left to spend", t):
        return "account.balance"
    if re.search(r"\bhour\b|o'clock|clock", t):
        return "txn.hour"
    if re.search(r"percent|per cent|%|percentage", t) and re.search(r"monthly|average", t):
        return "txn.amount_pct_of_monthly_avg"
    if re.search(r"days? ago|days? since|how many days", t) and re.search(r"first paid|first sent|first pa", t):
        return "counterparty.first_seen_days"
    if re.search(r"first paid|first sent|first time", t) and re.search(r"days?", t + f):
        return "counterparty.first_seen_days"
    if re.search(r"beneficiar|saved (this|the) payee|added (this|the) payee|payee was (saved|added)|"
                 r"(saved|added) (them|it|this payee|the payee) as", t):
        return "counterparty.mins_since_beneficiary_add"
    if re.search(r"whether .*(payee|it) is new|payee is new|is a new payee|never paid", t):
        return "counterparty.is_new"
    if re.search(r"confirmed|fraudster", t):
        return "counterparty.confirmed_fraud"
    if re.search(r"whether .*home|geo is (exactly )?(the )?home|made in (the customer's|their) (home|usual)", t):
        return "txn.geo_is_home"
    # ---- history features
    feat = match_feature(t)
    if feat is not None and not feat.startswith("unknown."):
        return feat
    # ---- event fields
    if feat is not None and window_of(t) is not None:
        return feat
    ef = event_field_of(t)
    if ef:
        return ef
    if feat is not None:
        return feat
    return "unknown." + re.sub(r"\W+", "_", t)[:40]


EVENT_PHRASES = [
    (r"average monthly|monthly average|avg monthly", "event.customer.avg_monthly_out"),
    (r"account (was )?opened|account age|days since .*open|how old .*account|age of (the|their) account",
     "event.customer.account_age_days"),
    (r"last active|since .* last activ|inactive|last activity", "event.customer.last_active_days"),
    (r"age band|age group|\baged?\b", "event.customer.age_band"),
    (r"segment", "event.customer.segment"),
    (r"usual (city|district|place)|home (city|district|geo|town)", "event.customer.home_geo"),
    (r"customer'?s? (id|identifier)|customer id|which customer|^\s*(the |this )?customer\s*$", "event.customer.id"),
    (r"saved payee'?s? bank|beneficiary'?s? bank", "event.beneficiary.bank"),
    (r"saved payee'?s? name|beneficiary'?s? name", "event.beneficiary.name"),
    (r"saved (as a )?payee|beneficiary", "event.beneficiary.account_id"),
    (r"payee'?s? bank|counterparty'?s? bank|bank of the payee|receiving bank", "event.counterparty.bank"),
    (r"payee'?s? name|name of the payee|counterparty'?s? name", "event.counterparty.name"),
    (r"payee'?s? account|payee account|counterparty'?s? account", "event.counterparty.account_id"),
    (r"first paid|first_seen|date .* first", "event.counterparty.first_seen"),
    (r"\bagent\b", "event.agent_id"),
    (r"\bcard (id|used|identifier)|which card", "event.card_id"),
    (r"merchant'?s? country|country of the merchant|merchant.*\bcountry|country.*merchant", "event.merchant.country"),
    (r"merchant'?s? categor|what the merchant sells|merchant sells|category of the merchant", "event.merchant.category"),
    (r"\bmerchant\b", "event.merchant.id"),
    (r"entry mode|how the card was used", "event.entry_mode"),
    (r"biller|kind of bill|bill categor|type of bill|bill is for|bill was for|bill type|what the bill", "event.biller_category"),
    (r"remittance came from|source country|country .* remittance|remittance .* country|sent from abroad", "event.source_country"),
    (r"who paid the salary|salary (source|payer)|employer|paid the salary|source of the salary", "event.source"),
    (r"old device|device before|previous device", "event.old_device_id"),
    (r"new device|device after", "event.new_device_id"),
    (r"\bmethod\b|how the password was reset", "event.method"),
    (r"\bmemo\b|\bnote\b|wrote", "event.memo"),
    (r"\brail\b", "event.rail"),
    (r"\bdevice\b", "event.device_id"),
    (r"where (this|the) (event|transfer|payment|cash-?out|login) was made|\bgeo\b|city or district|"
     r"made from|place where|location", "event.geo"),
    (r"ref(erenced)? seq|earlier event the verdict", "event.ref_seq"),
    (r"verdict", "event.verdict"),
    (r"whether the login (worked|succeeded)|login worked|login succeeded|success", "event.success"),
    (r"event type|type of (the )?event|kind of event", "event.type"),
    (r"\bamount\b|how much|taka", "event.amount"),
    (r"account (id|identifier|number)|customer'?s? (own )?account\b", "event.account_id"),
]


def event_field_of(t):
    for pat, name in EVENT_PHRASES:
        if re.search(pat, t):
            return name
    return None
