import json
from app.compiler import compile_rule
P = "If {c}, hold it for the analysts as an account takeover, and keep checking the rest."
CASES = [
 ("no more than 10 minutes have passed since the customer's latest password reset", {"fact":"f.mins_since_reset","op":"lte","value":10}),
 ("fewer than 5 minutes have passed since the customer last logged in successfully", {"fact":"f.mins_since_login","op":"lt","value":5}),
 ("the customer last changed devices 20 minutes ago or less", {"fact":"f.mins_since_device_change","op":"lte","value":20}),
 ("the account has made 3 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 15 minutes before this one", {"fact":"f.out_count_15m","op":"gte","value":3}),
 ("the total of this account's outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 90 minutes before this one is at least 100000 Taka", {"fact":"f.out_sum_90m","op":"gte","value":100000}),
 ("the amount is more than 3 times... ", None),
 ("the customer's last activity before tonight was 180 days ago or more", {"fact":"event.customer.last_active_days","op":"gte","value":180}),
 ("the customer has been inactive for at least 365 days", {"fact":"event.customer.last_active_days","op":"gte","value":365}),
 ("the account was opened less than 30 days ago", {"fact":"event.customer.account_age_days","op":"lt","value":30}),
 ("the transfer goes to a payee the customer first paid 2 days ago or less", {"fact":"counterparty.first_seen_days","op":"lte","value":2}),
 ("the payee was added as a beneficiary by this customer less than 30 minutes ago", {"fact":"counterparty.mins_since_beneficiary_add","op":"lt","value":30}),
 ("the event happened at an hour on the Dhaka clock of 1 or more", {"fact":"txn.hour","op":"gte","value":1}),
 ("the place where the payment was made is not the customer's usual city or district", {"fact":"txn.geo_is_home","op":"eq","value":False}),
 ("whether the place is exactly the customer's usual city or district is false", {"fact":"txn.geo_is_home","op":"eq","value":False}),
 ("the customer's SIM card was replaced 30 minutes ago or less", {"fact":"f.mins_since_sim_swap","op":"lte","value":30}),
 ("the memo contains any of these, ignoring case: \"লটারি\", \"lottery\"", {"fact":"event.memo","op":"contains_any","value":["লটারি","lottery"]}),
 ("the payee's account is \"X-771\"", {"fact":"event.counterparty.account_id","op":"eq","value":"X-771"}),
 ("the customer's home city is \"Rajshahi\"", {"fact":"event.customer.home_geo","op":"eq","value":"Rajshahi"}),
 ("the card is being used online", {"fact":"event.entry_mode","op":"eq","value":"ONLINE"}),
 ("the merchant is based in a country that is none of these: \"BD\"", {"fact":"event.merchant.country","op":"not_in","value":["BD"]}),
 ("the customer belongs to the student segment", {"fact":"event.customer.segment","op":"eq","value":"STUDENT"}),
 ("the customer's age band is one of 46-59, 60+", {"fact":"event.customer.age_band","op":"in","value":["46-59","60+"]}),
 ("the number of different payee... ", None),
 ("the largest MFS cash-out from the same account in the 45 minutes before this one is missing or null", {"fact":"f.cash_max_45m","op":"is_missing","value":None}),
 ("the memo on the most recent earlier transfer from this account is \"gift\"", {"fact":"f.last_memo","op":"eq","value":"gift"}),
 ("the payee has already been confirmed as a fraudster", {"fact":"counterparty.confirmed_fraud","op":"eq","value":True}),
 ("the customer's average monthly outgoing amount is less than 5000 Taka", {"fact":"event.customer.avg_monthly_out","op":"lt","value":5000}),
 ("the amount is at least 400 percent of the customer's average monthly outgoing amount", {"fact":"txn.amount_pct_of_monthly_avg","op":"gte","value":400}),
 ("the money is sent over BEFTN", {"fact":"event.rail","op":"eq","value":"BEFTN"}),
 ("the transfer is internal, to another account at this bank", {"fact":"event.rail","op":"eq","value":"INTERNAL"}),
 ("the customer's latest password reset was done by \"CALL_CENTER\"", {"fact":"f.last_reset_method","op":"eq","value":"CALL_CENTER"}),
 ("the device the customer moved to in their latest device change is something other than \"D-1\"", {"fact":"f.new_device","op":"neq","value":"D-1"}),
 ("the device used is \"D-ff02\"", {"fact":"event.device_id","op":"eq","value":"D-ff02"}),
]
bad=0
for c, exp in CASES:
    if exp is None: continue
    try: w = compile_rule(P.format(c=c))["when"]
    except Exception as e: w = f"ERR {e}"
    if w != exp: bad+=1; print("BAD", c[:85], "\n   got", json.dumps(w, ensure_ascii=False), "\n   exp", json.dumps(exp, ensure_ascii=False))
print("bad", bad, "of", sum(1 for _,e in CASES if e))
