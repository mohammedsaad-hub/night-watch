import json
from app.compiler import compile_rule
P = "If {c}, decline it as mule activity and keep checking the rest."
CASES = [
 ('the customer\'s own account at the bank is "A-113"', "event.account_id"),
 ('the customer is "C-113"', "event.customer.id"),
 ("the days since the customer's account was opened are less than 30", "event.customer.account_age_days"),
 ("the customer's average monthly outgoing amount is 0", "event.customer.avg_monthly_out"),
 ('the customer\'s usual city or district is "Rajshahi"', "event.customer.home_geo"),
 ('the place where this event was made is "Dhaka"', "event.geo"),
 ('the device used is "D-ff02"', "event.device_id"),
 ('the free text the customer wrote contains any of these, ignoring case: "invest"', "event.memo"),
 ('the payee\'s account is "X-771"', "event.counterparty.account_id"),
 ('the payee\'s bank is "Eastern Bank"', "event.counterparty.bank"),
 ('the payee\'s name contains any of these, ignoring case: "traders"', "event.counterparty.name"),
 ("the date this customer first paid this payee is missing or null", "event.counterparty.first_seen"),
 ('the MFS agent who paid the cash out is "AG-7"', "event.agent_id"),
 ('the card used is "K-1"', "event.card_id"),
 ('the merchant is "M-55"', "event.merchant.id"),
 ('what the merchant sells is "GAMING"', "event.merchant.category"),
 ('the merchant\'s country is none of these: "BD"', "event.merchant.country"),
 ("how the card was used is \"ONLINE\"", "event.entry_mode"),
 ('the kind of bill is "ELECTRICITY"', "event.biller_category"),
 ('who paid the salary is "ACME"', "event.source"),
 ('where the remittance came from is "AE"', "event.source_country"),
 ("whether the login worked is false", "event.success"),
 ('the device before the change is "D-1"', "event.old_device_id"),
 ('the device after the change is "D-2"', "event.new_device_id"),
 ('how the password was reset is "CALL_CENTER"', "event.method"),
 ('the account saved as a payee is "X-1"', "event.beneficiary.account_id"),
 ('the saved payee\'s bank is "B"', "event.beneficiary.bank"),
 ('the saved payee\'s name is "N"', "event.beneficiary.name"),
 ('the analysts\' verdict is "FRAUD"', "event.verdict"),
 ('the event type is "TRANSFER"', "event.type"),
 ("the amount in whole Taka is more than 1000", "event.amount"),
 ('the customer\'s age band is "60+"', "event.customer.age_band"),
 ("the days since the customer was last active before tonight are 90 or more", "event.customer.last_active_days"),
 ('the transfer rail is "RTGS"', "event.rail"),
]
bad=0
for c, exp in CASES:
    try: w = compile_rule(P.format(c=c))["when"]; f = w.get("fact")
    except Exception as e: w = f"ERR {e}"; f=None
    if f != exp: bad+=1; print("BAD", exp, "<-", c[:80], "\n   ", json.dumps(w, ensure_ascii=False))
print("bad", bad, "of", len(CASES))
