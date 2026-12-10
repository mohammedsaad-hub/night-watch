import json, sys
from app.compiler import compile_rule
CASES = [
 ("If the number of card payments with the same card in the 10 minutes before this one is 3 or more, decline it as card testing and keep checking the rest.",
  {"fact":"f.card_count_10m","op":"gte","value":3}),
 ("Hold it for the analysts as mule activity if the number of different accounts that sent transfers to this payee account in the 60 minutes before this event, counting this one, is at least 3. Don't check any further rules.",
  {"fact":"f.senders_to_cp_60m","op":"gte","value":3}),
 ("If the customer's segment is one of \"ELDERLY\", and it's a transfer to a payee they have never paid before, hold it as a social engineering scam and keep checking the rest.", None),
 ("If it is not the case that the merchant's country is one of these: \"BD\", decline it as card testing and don't check any further rules.",
  {"not":{"fact":"event.merchant.country","op":"in","value":["BD"]}}),
 ("If the memo contains any of these, ignoring case: \"invest\", \"bonus\", \"prize\", then hold it for the analysts as a social engineering scam, and keep checking the rest.",
  {"fact":"event.memo","op":"contains_any","value":["invest","bonus","prize"]}),
 ("If the customer was last active 365 days ago or more and the amount is at least 20000 Taka, decline it as a dormant reactivation, freeze the account, and don't check any further rules.",
  {"all":[{"fact":"event.customer.last_active_days","op":"gte","value":365},{"fact":"event.amount","op":"gte","value":20000}]}),
 ("Approve it with no fraud reason and don't check any further rules when the payee has been confirmed as a fraudster by the analysts is false.", None),
 ("If the total amount of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from this account in the 30 minutes before this one, including this one, is more than 100000, hold it as mule activity and keep checking the rest.",
  {"fact":"f.out_sum_30m_inc","op":"gt","value":100000}),
 ("If the largest MFS cash-out from this account in the 45 minutes before this one is less than 5000, approve it with no fraud reason and keep checking the rest.",
  {"fact":"f.cash_max_45m","op":"lt","value":5000}),
 ("If either the amount is 200 percent of the customer's average monthly outgoing amount or more, or the hour on a Dhaka clock is less than 5, hold it as an account takeover and keep checking the rest.",
  {"any":[{"fact":"txn.amount_pct_of_monthly_avg","op":"gte","value":200},{"fact":"txn.hour","op":"lt","value":5}]}),
 ("If the customer's password was reset 30 minutes ago or less, and the latest reset method is \"CALL_CENTER\", decline it as an account takeover and don't check any further rules.",
  {"all":[{"fact":"f.mins_since_reset","op":"lte","value":30},{"fact":"f.last_reset_method","op":"eq","value":"CALL_CENTER"}]}),
 ("If the number of different MFS agents that paid cash-outs from this account in the 90 minutes before this one, including this one, is 3 or more, decline it as mule activity and keep checking the rest.",
  {"fact":"f.agents_90m","op":"gte","value":3}),
 ("If the payee was added as a beneficiary 10 minutes ago or less, hold it for the analysts as a social engineering scam, and keep checking the rest.",
  {"fact":"counterparty.mins_since_beneficiary_add","op":"lte","value":10}),
 ("If the customer's risk score is more than 80, decline it as an account takeover and don't check any further rules.", "unknown"),
 ("If the rail is RTGS and the amount is at least 500000, hold it as an account takeover and keep checking the rest.",
  {"all":[{"fact":"event.rail","op":"eq","value":"RTGS"},{"fact":"event.amount","op":"gte","value":500000}]}),
 ("If the customer is aged 60 or more and the account balance before this payment is less than 1000, hold it for the analysts as a social engineering scam and keep checking the rest.",
  {"all":[{"fact":"event.customer.age_band","op":"eq","value":"60+"},{"fact":"account.balance","op":"lt","value":1000}]}),
 ("If all of these are true: the card was used online, the merchant's category is \"GAMING\", and the number of card payments of 100 Taka or less on the same card in the 10 minutes before this one is at least 2, decline it as card testing, freeze the account, and don't check any further rules.",
  {"all":[{"fact":"event.entry_mode","op":"eq","value":"ONLINE"},{"fact":"event.merchant.category","op":"eq","value":"GAMING"},{"fact":"f.small_card_10m","op":"gte","value":2}]}),
 ("If whether the payee is new equals the number 1, decline it as mule activity and keep checking the rest.",
  {"fact":"counterparty.is_new","op":"eq","value":1}),
 ("If the number of failed logins from the same device in the 30 minutes before this event is 3 or more, hold it as an account takeover and keep checking the rest.",
  {"fact":"f.dev_fail_30m","op":"gte","value":3}),
 ("If the customer failed to log in 1 or more times in the 25 minutes before this event, hold it as an account takeover and keep checking the rest.",
  {"fact":"f.failed_25m","op":"gte","value":1}),
 ("If the minutes since the customer's last successful login is 5 or less, approve it with no fraud reason and keep checking the rest.",
  {"fact":"f.mins_since_login","op":"lte","value":5}),
 ("If the memo of the latest earlier transfer from this account is missing or null, hold it as mule activity and keep checking the rest.",
  {"fact":"f.last_memo","op":"is_missing","value":None}),
]
bad = 0
for text, exp in CASES:
    try:
        got = compile_rule(text)["when"]
    except Exception as e:
        got = f"ERR {e}"
    if exp is None: print("?? ", json.dumps(got)); continue
    if exp == "unknown":
        okk = isinstance(got, dict) and str(got.get("fact","")).startswith("unknown")
    else:
        okk = got == exp
    if not okk:
        bad += 1; print("BAD", text[:90], "\n    got", json.dumps(got), "\n    exp", json.dumps(exp))
print("bad", bad, "of", len(CASES))
