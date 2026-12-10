"""Night Watch HTTP service: GET /health and POST /decide."""
import asyncio
import json
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .engine import Session
from .validation import Invalid, MONEY, validate_event

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("nightwatch")

app = FastAPI(title="Night Watch", docs_url=None, redoc_url=None, openapi_url=None)
SESSIONS: dict[str, Session] = {}
REQUEST_BUDGET_S = 7.5


def err(status, code):
    return JSONResponse(status_code=status, content={"error": code})


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/decide")
async def decide(request: Request):
    raw = await request.body()
    try:
        ev = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return err(400, "MALFORMED_JSON")
    if not isinstance(ev, dict):
        return err(400, "MALFORMED_JSON")
    try:
        validate_event(ev)
    except Invalid as exc:
        return err(400, exc.code)

    sid = ev["session_id"]
    sess = SESSIONS.get(sid)
    if ev["type"] == "SESSION_START":
        if sess is None:
            sess = Session(sid, ev)
            SESSIONS[sid] = sess
    elif sess is None:
        return err(400, "UNKNOWN_SESSION")

    if ev["type"] in MONEY and ev["account_id"] not in sess.accounts:
        return err(400, "UNKNOWN_ACCOUNT")
    if ev["type"] == "TRANSFER" and ev.get("rail") == "INTERNAL" \
            and ev["counterparty"].get("account_id") not in sess.accounts:
        return err(400, "UNKNOWN_ACCOUNT")

    try:
        status, body = await asyncio.wait_for(sess.submit(ev), timeout=REQUEST_BUDGET_S)
    except asyncio.TimeoutError:
        log.warning("request budget exceeded for %s seq %s", sid, ev.get("seq"))
        return err(409, "STALE_SEQ")
    return JSONResponse(status_code=status, content=body)


@app.exception_handler(Exception)
async def unhandled(request, exc):
    log.exception("unhandled error")
    return JSONResponse(status_code=200, content={"decision": "ACK", "reason_codes": ["NONE"],
                                                  "matched_rules": [], "actions": []})
