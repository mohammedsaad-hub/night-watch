import asyncio, json, sys, uuid, time
import httpx
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
C = {"id":"C-1","segment":"SALARIED","age_band":"26-35","account_age_days":100,"last_active_days":1,"avg_monthly_out":10000,"home_geo":"Dhaka"}
C2 = dict(C, id="C-2")
def ts(m): h, mm = divmod(m, 60); return f"2026-12-10T{22+h:02d}:{mm:02d}:00+06:00"
fails = 0
def check(name, got, exp):
    global fails
    st, b = got
    for k, v in exp.items():
        if k == "status":
            if st != v: fails += 1; print("FAIL", name, "status", st, "!=", v, b); return
        elif (b or {}).get(k) != v:
            fails += 1; print("FAIL", name, k, (b or {}).get(k), "!=", v); return
    print("ok  ", name)
async def main():
    sid = "E-" + uuid.uuid4().hex[:6]
    async with httpx.AsyncClient(base_url=BASE, timeout=10) as c:
        async def post(ev, raw=None):
            r = await c.post("/decide", content=raw if raw is not None else json.dumps(ev))
            try: return r.status_code, r.json()
            except Exception: return r.status_code, None
        def ev(seq, typ, m, **kw):
            e = {"session_id": sid, "seq": seq, "type": typ, "ts": ts(m), "received_at": ts(m)}
            e.update(kw); return e
        rules = {"version":"R","default":{"decision":"APPROVE","reason":"NONE"},"rules":[
          {"id":"R-B","priority":20,"enabled":True,"text":"If the amount is at least 5000 Taka, hold it for the analysts as mule activity, and keep checking the rest."},
          {"id":"R-A","priority":10,"enabled":True,"text":"If the amount is at least 9000 Taka, decline it as an account takeover, freeze the account, and keep checking the rest."},
          {"id":"R-OFF","priority":1,"enabled":False,"text":"If the hour on a Dhaka clock is 0 or more, decline it as card testing and don't check any further rules."}]}
        start = ev(1, "SESSION_START", 0, config={"night_start":ts(0),"night_end":"2026-12-11T04:00:00+06:00","hold_capacity_per_hour":1,"gap_timeout_ms":1500,
                  "accounts":[{"account_id":"A-1","customer_id":"C-1","balance":20000},{"account_id":"A-2","customer_id":"C-2","balance":0}],"rules":rules})
        check("unknown session", await post(ev(2,"SIM_SWAP",1,customer=C)), {"status":400,"error":"UNKNOWN_SESSION"})
        check("start", await post(start), {"status":200,"decision":"ACK"})
        check("malformed", await post(None, raw="{bad"), {"status":400,"error":"MALFORMED_JSON"})
        check("array body", await post(None, raw="[1]"), {"status":400,"error":"MALFORMED_JSON"})
        check("unknown type", await post(ev(2,"FOO",1)), {"status":400,"error":"UNKNOWN_TYPE"})
        check("missing field", await post(ev(2,"SIM_SWAP",1)), {"status":400,"error":"MISSING_FIELD"})
        check("null field", await post(ev(2,"SIM_SWAP",1,customer=None)), {"status":400,"error":"MISSING_FIELD"})
        tr = lambda seq,m,amt,**kw: ev(seq,"TRANSFER",m,customer=C,account_id="A-1",amount=amt,rail="NPSB",device_id="D-1",geo="Dhaka",
                        counterparty={"account_id":"X-9","bank":"B","name":"N","first_seen":None},**kw)
        check("neg amount", await post(tr(2,1,-5)), {"status":400,"error":"INVALID_FIELD"})
        check("float amount", await post(tr(2,1,5.5)), {"status":400,"error":"INVALID_FIELD"})
        check("bad rail", await post(dict(tr(2,1,5), rail="SWIFT")), {"status":400,"error":"INVALID_FIELD"})
        check("bad ts", await post(dict(tr(2,1,5), ts="2026-12-10 22:01:00")), {"status":400,"error":"INVALID_FIELD"})
        check("unknown acct", await post(dict(tr(2,1,5), account_id="A-404")), {"status":400,"error":"UNKNOWN_ACCOUNT"})
        check("internal unknown cp", await post(dict(tr(2,1,5), rail="INTERNAL")), {"status":400,"error":"UNKNOWN_ACCOUNT"})
        # seq 2: HOLD 6000 (R-B), capacity 1 -> used
        check("hold", await post(tr(2,1,6000)), {"status":200,"decision":"HOLD","reason_codes":["MULE_ACTIVITY"],"matched_rules":["R-B"],"balance_after":14000})
        check("dup", await post(dict(tr(2,1,6000), received_at=ts(2))), {"status":200,"decision":"HOLD","balance_after":14000})
        check("mismatch", await post(tr(2,1,6001)), {"status":409,"error":"PAYLOAD_MISMATCH"})
        # seq 3: second hold same hour -> capacity exceeded -> APPROVE
        check("cap exceeded", await post(tr(3,2,5000)), {"decision":"APPROVE","reason_codes":["HOLD_CAPACITY_EXCEEDED"],"matched_rules":["R-B"],"balance_after":9000})
        # seq 4: salary credit
        check("credit", await post(ev(4,"SALARY_CREDIT",3,customer=C,account_id="A-1",amount=1000,source="ACME")), {"decision":"APPROVE","reason_codes":["NONE"],"balance_after":10000})
        # seq 5: insufficient
        check("insufficient", await post(tr(5,4,10001)), {"decision":"DECLINE","reason_codes":["INSUFFICIENT_FUNDS"],"matched_rules":[],"balance_after":10000})
        # seq 6: verdict LEGIT on seq 2 -> captured, balance unchanged
        check("verdict", await post(ev(6,"ANALYST_VERDICT",5,ref_seq=2,verdict="FRAUD")), {"decision":"ACK"})
        # FRAUD releases 6000 -> 16000; payee X-9 confirmed fraud
        check("after release", await post(ev(7,"REMITTANCE_IN",6,customer=C,account_id="A-1",amount=1,source_country="AE")), {"balance_after":16001})
        # seq 8: 9500 -> both rules match; strictest DECLINE, freeze
        check("decline+freeze", await post(tr(8,7,9500)), {"decision":"DECLINE","reason_codes":["ACCOUNT_TAKEOVER","MULE_ACTIVITY"],"matched_rules":["R-A","R-B"],
              "actions":[{"type":"FREEZE","account_id":"A-1"}],"balance_after":16001})
        check("frozen", await post(tr(9,8,10)), {"decision":"DECLINE","reason_codes":["ACCOUNT_FROZEN"],"balance_after":16001})
        # out of order: send 11 then 10
        r11 = asyncio.create_task(post(ev(11,"SIM_SWAP",10,customer=C)))
        await asyncio.sleep(0.05)
        check("ooo 10", await post(ev(10,"SIM_SWAP",9,customer=C)), {"decision":"ACK"})
        check("ooo 11", await r11, {"decision":"ACK"})
        # gap: send 13 (12 lost) -> answered after ~1.5s
        t0 = time.time()
        check("gap 13", await post(ev(13,"SIM_SWAP",12,customer=C)), {"decision":"ACK"})
        print("     gap wait %.2fs" % (time.time()-t0))
        check("stale 12", await post(ev(12,"SIM_SWAP",11,customer=C)), {"status":409,"error":"STALE_SEQ"})
        check("end", await post(ev(14,"SESSION_END",13)), {"decision":"ACK"})
        # isolation: second session same ids
        sid2 = sid + "b"
        s2 = dict(start, session_id=sid2)
        check("iso start", await post(s2), {"decision":"ACK"})
        check("iso balance", await post(dict(tr(2,1,100), session_id=sid2)), {"decision":"APPROVE","balance_after":19900})
    print("FAILS", fails)
asyncio.run(main())

async def multi_gap():
    """Three consecutive lost seqs: the waiting event must be answered after ~1 gap, not 3."""
    sid = "G-" + uuid.uuid4().hex[:6]
    async with httpx.AsyncClient(base_url=BASE, timeout=10) as c:
        T = "2026-12-10T22:00:00+06:00"
        await c.post("/decide", json={"session_id": sid, "seq": 1, "type": "SESSION_START", "ts": T, "received_at": T,
            "config": {"night_start": T, "night_end": "2026-12-11T04:00:00+06:00", "hold_capacity_per_hour": 1, "gap_timeout_ms": 1500,
                       "accounts": [], "rules": {"version": "x", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": []}}})
        t0 = time.time()
        r = await c.post("/decide", json={"session_id": sid, "seq": 5, "type": "SIM_SWAP", "ts": "2026-12-10T22:05:00+06:00",
                                          "received_at": "2026-12-10T22:05:00+06:00", "customer": C})
        dt = time.time() - t0
        ok = r.status_code == 200 and dt < 2.5
        r2 = await c.post("/decide", json={"session_id": sid, "seq": 3, "type": "SIM_SWAP", "ts": "2026-12-10T22:03:00+06:00",
                                           "received_at": "2026-12-10T22:03:00+06:00", "customer": C})
        ok = ok and r2.status_code == 409 and r2.json() == {"error": "STALE_SEQ"}
        print(("ok  " if ok else "FAIL") + f" multi-gap answered in {dt:.2f}s, late seq 3 -> {r2.status_code} {r2.json()}")
        global fails
        fails += 0 if ok else 1
asyncio.run(multi_gap())
print("FAILS", fails)
