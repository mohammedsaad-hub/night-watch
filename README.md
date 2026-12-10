# Night Watch — real-time fraud rule engine (BYTE CITY Mission 01)

An HTTP service that plays the bank's real-time rule engine for a simulated night: it puts every event back
in order, keeps every balance, hold and freeze right, compiles the risk desk's spoken-English rules into exact
rules on the spot, and returns the one correct decision synchronously.

## API

| Method | Path | Behaviour |
|---|---|---|
| GET | `/health` | `200 {"status":"ok"}` |
| POST | `/decide` | One event in, one decision out (all 15 event types) |

Success: `200 {"decision","reason_codes","matched_rules","actions"[,"balance_after","facts","explanation"]}`.
Errors: `400 MALFORMED_JSON | MISSING_FIELD | INVALID_FIELD | UNKNOWN_TYPE | UNKNOWN_SESSION | UNKNOWN_ACCOUNT`,
`409 PAYLOAD_MISMATCH | STALE_SEQ`.

## How it works

```
POST /decide
  -> JSON + schema validation (400s; invalid events change no state)
  -> session lookup (UNKNOWN_SESSION / UNKNOWN_ACCOUNT)
  -> idempotency: known seq -> stored answer, or 409 PAYLOAD_MISMATCH
  -> reorder buffer: events wait for their turn; a missing seq is given up after
     config.gap_timeout_ms, a late copy then gets 409 STALE_SEQ
  -> serial per-night processor (single asyncio loop => no races, nights isolated)
       money in -> frozen -> funds -> rule engine -> hold capacity -> freeze -> apply & store
```

| Module | Responsibility |
|---|---|
| `app/validation.py` | Exact request schema per event type, timestamp format, enums |
| `app/engine.py` | Per-night state, reorder buffer + gap timer, ledger, holds, analyst verdicts, freeze, decision pipeline |
| `app/features.py` | The full keyword table as data: 8 built-in facts and 45+ history features (window, key, inclusion, filter) |
| `app/evaluator.py` | Strict condition semantics: missing/type-mismatch leaves are false, `not` inverts, NFC + case-folded `contains_any` |
| `app/compiler.py` | Deterministic English-to-rule compiler (no external AI call at runtime) |

### Rule compiler
The desk follows fixed conventions (Rule Language §1.7), so the compiler is deterministic and offline:

1. Split the outcome (decide / reason / freeze / stop words) from the condition.
2. Protect quoted values and event-kind lists, then parse structure: `both…and`, `either…or`,
   `all of these:`, `any one of these:`, `N things:`, `it is not the case that`, empty groups.
3. Map each leaf phrase to exactly one keyword by its attributes — aggregation (count / sum / largest /
   different / minutes since / latest), event kinds, shared key (account, customer, card, device, payee),
   window, whether the current event counts, and filters. Phrases that match no keyword compile to an
   undefined fact, which reads as missing, as the spec requires.
4. Parse comparator and value with strict typing (`the number 1`, `the string "7000"`, enums in plain words).

Compiled rules are evaluated in `priority`, then `id` order; `stop` ends evaluation. The final decision is the
strictest matched decision (DECLINE > HOLD > APPROVE); `reason_codes` lists, in evaluation order, the reasons of
the matched rules whose decision is that winning decision; `matched_rules` lists every matched rule.
A duplicate delivery (same `session_id`, `seq` and payload, `received_at` may differ) gets the first answer again.

## Run locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --port 8765 --workers 1
```

Must run with **one worker**: all night state is in memory.

## Tests

```bash
pip install -r requirements-dev.txt
python tests/replay.py <Night_Watch_Night_0.json> http://127.0.0.1:8765   # practice night, field-by-field diff
python tests/edge.py http://127.0.0.1:8765                                  # validation, idempotency, ordering, ledger
for t in phrasings phrasings2 phrasings3 phrasings4 phrasings5 structure; do PYTHONPATH=. python tests/$t.py; done
PYTHONPATH=. python tests/fuzz.py 1 500 2   # round-trip fuzzer: random rule -> desk-style English -> compiler -> compare
```

## Deployment

Railway, from this repository (`railway.json`): one replica, start command
`uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`, health check `/health`.
No environment variables or secrets are required.

## Tech stack

Python 3.12, FastAPI, Uvicorn. Test tooling: httpx. No database, no external services.

## Credits (open-source)

- [FastAPI](https://github.com/fastapi/fastapi) (MIT): HTTP framework.
- [Uvicorn](https://github.com/encode/uvicorn) (BSD-3-Clause): ASGI server.
- [HTTPX](https://github.com/encode/httpx) (BSD-3-Clause): HTTP client used by the test scripts only.
- Python standard library (`asyncio`, `json`, `re`, `unicodedata`, `datetime`).

No pre-trained models, datasets or external APIs are used.

## Known limitations

- State is in memory; a process restart in the middle of a night loses that night.
- The compiler covers the published conventions and many paraphrases; an unseen phrasing that cannot be mapped
  makes that one rule unavailable (the rest of the ruleset still runs) rather than failing the request.

## AI development assistance

Claude (Anthropic), used through Claude Code: assisted with specification analysis, implementation, debugging,
tests and documentation. All code was reviewed by the team.
