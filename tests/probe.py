"""Live probe: True if the deployed service runs the parser with the 'city or district' fix."""
import json, sys, uuid, httpx
U = sys.argv[1]
sid = "PROBE-" + uuid.uuid4().hex[:6]
C = {"id":"C-1","segment":"SALARIED","age_band":"26-35","account_age_days":100,"last_active_days":1,"avg_monthly_out":10000,"home_geo":"Rajshahi"}
T = "2026-12-10T22:00:00+06:00"
rules = {"version":"p","default":{"decision":"APPROVE","reason":"NONE"},"rules":[{"id":"R1","priority":1,"enabled":True,
  "text":"If the place where the transfer was made is not the customer's usual city or district, decline it as mule activity and keep checking the rest."},
  {"id":"R2","priority":2,"enabled":True,"text":"If the number of transfers or MFS cash-outs of at least 10000 Taka made from the same device in the 60 minutes before this one is 2 or more, hold it as mule activity and keep checking the rest."}]}
with httpx.Client(base_url=U, timeout=15) as c:
    c.post("/decide", json={"session_id":sid,"seq":1,"type":"SESSION_START","ts":T,"received_at":T,"config":{"night_start":T,"night_end":"2026-12-11T04:00:00+06:00",
        "hold_capacity_per_hour":1,"gap_timeout_ms":1500,"accounts":[{"account_id":"A-1","customer_id":"C-1","balance":1000}],"rules":rules}})
    r = c.post("/decide", json={"session_id":sid,"seq":2,"type":"TRANSFER","ts":"2026-12-10T22:01:00+06:00","received_at":"2026-12-10T22:01:00+06:00","customer":C,
        "account_id":"A-1","amount":10,"rail":"NPSB","device_id":"D","geo":"Dhaka","counterparty":{"account_id":"X-1","bank":"b","name":"n","first_seen":None}}).json()
    print(json.dumps(r))
    sys.exit(0 if r.get("matched_rules") == ["R1"] and r.get("facts") == {"txn.geo_is_home": False, "f.dev_big_60m": 0} else 1)
