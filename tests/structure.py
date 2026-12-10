import json
from app.compiler import compile_rule
A = {"fact":"event.amount","op":"gte","value":50000}
N = {"fact":"counterparty.is_new","op":"eq","value":True}
S = {"fact":"f.mins_since_sim_swap","op":"lte","value":60}
H = {"fact":"txn.hour","op":"lt","value":6}
CASES = [
 ("Decline it as an account takeover when both the amount is at least 50000 Taka and the customer's SIM was swapped 60 minutes ago or less. Keep checking the rest.",
  {"all":[A,S]}, ("DECLINE","ACCOUNT_TAKEOVER",False,False)),
 ("Hold it for the analysts as an account takeover if any one of these is true: the amount is at least 50000 Taka, the customer's SIM was swapped 60 minutes ago or less, or the hour on a Dhaka clock is less than 6. Don't check any further rules.",
  {"any":[A,S,H]}, ("HOLD","ACCOUNT_TAKEOVER",False,True)),
 ("If it is not the case that both the amount is at least 50000 Taka and it's a transfer to a payee they have never paid before, approve it with no fraud reason and keep checking the rest.",
  {"not":{"all":[A,N]}}, ("APPROVE","NONE",False,False)),
 ("When two things are both true: the amount is at least 50000 Taka and the hour on a Dhaka clock is less than 6, decline it as mule activity, freeze the account, and don't check any further rules.",
  {"all":[A,H]}, ("DECLINE","MULE_ACTIVITY",True,True)),
 ("If either the amount is at least 50000 Taka or both the customer's SIM was swapped 60 minutes ago or less and the hour on a Dhaka clock is less than 6, hold it as an account takeover and keep checking the rest.",
  {"any":[A,{"all":[S,H]}]}, ("HOLD","ACCOUNT_TAKEOVER",False,False)),
 ("If all of an empty list of conditions are met, which is always true, approve it with no fraud reason and keep checking the rest.",
  {"all":[]}, ("APPROVE","NONE",False,False)),
 ("If the rail is one of an empty list of values, which is never true, decline it as card testing and keep checking the rest.",
  {"fact":"event.rail","op":"in","value":[]}, ("DECLINE","CARD_TESTING",False,False)),
 ("If the customer's segment is none of these: \"STUDENT\", \"ELDERLY\", and the amount is at least 50000 Taka, hold it as a social engineering scam and keep checking the rest.",
  {"all":[{"fact":"event.customer.segment","op":"not_in","value":["STUDENT","ELDERLY"]},A]}, ("HOLD","SOCIAL_ENGINEERING_SCAM",False,False)),
 ("If the payee's name is something other than \"Rakib Traders\", decline it as mule activity and keep checking the rest.",
  {"fact":"event.counterparty.name","op":"neq","value":"Rakib Traders"}, ("DECLINE","MULE_ACTIVITY",False,False)),
 ("If the amount is not equal to the string \"7000\", hold it as mule activity and keep checking the rest.",
  {"fact":"event.amount","op":"neq","value":"7000"}, ("HOLD","MULE_ACTIVITY",False,False)),
 ("Approve it with no fraud reason, and keep checking the rest, if the amount is no more than 100 Taka.",
  {"fact":"event.amount","op":"lte","value":100}, ("APPROVE","NONE",False,False)),
 ("If the customer's account age is less than -5 days, decline it as a dormant reactivation and keep checking the rest.",
  {"fact":"event.customer.account_age_days","op":"lt","value":-5}, ("DECLINE","DORMANT_REACTIVATION",False,False)),
 ("If the memo is missing or null and the amount is at least 50000 Taka, hold it as mule activity and keep checking the rest.",
  {"all":[{"fact":"event.memo","op":"is_missing","value":None},A]}, ("HOLD","MULE_ACTIVITY",False,False)),
 ("If three things hold: the amount is at least 50000 Taka, it's a transfer to a payee they have never paid before, and it is not the case that the hour on a Dhaka clock is less than 6, decline it as an account takeover and don't check any further rules.",
  {"all":[A,N,{"not":H}]}, ("DECLINE","ACCOUNT_TAKEOVER",False,True)),
 ("If the transfer is sent by RTGS, hold it for the analysts as mule activity, and keep checking the rest.",
  {"fact":"event.rail","op":"eq","value":"RTGS"}, ("HOLD","MULE_ACTIVITY",False,False)),
 ("If the customer is an elderly customer and the amount is at least 50000 Taka, hold it as a social engineering scam and keep checking the rest.",
  {"all":[{"fact":"event.customer.segment","op":"eq","value":"ELDERLY"},A]}, ("HOLD","SOCIAL_ENGINEERING_SCAM",False,False)),
 ("If the event type is \"CARD_TXN\", approve it with no fraud reason and keep checking the rest.",
  {"fact":"event.type","op":"eq","value":"CARD_TXN"}, ("APPROVE","NONE",False,False)),
 ("If the payee is confirmed as a fraudster by the bank's analysts, decline it as mule activity, freeze the account, and don't check any further rules.",
  {"fact":"counterparty.confirmed_fraud","op":"eq","value":True}, ("DECLINE","MULE_ACTIVITY",True,True)),
 ("If whether the payee has been confirmed as a fraudster is true, decline it as mule activity and don't check any further rules.",
  {"fact":"counterparty.confirmed_fraud","op":"eq","value":True}, ("DECLINE","MULE_ACTIVITY",False,True)),
 ("If the amount as a percentage of the customer's average monthly outgoing amount is more than 300, hold it as an account takeover and keep checking the rest.",
  {"fact":"txn.amount_pct_of_monthly_avg","op":"gt","value":300}, ("HOLD","ACCOUNT_TAKEOVER",False,False)),
 ("If what the customer could still spend from the account just before this event is less than 1000 Taka, hold it as an account takeover and keep checking the rest.",
  {"fact":"account.balance","op":"lt","value":1000}, ("HOLD","ACCOUNT_TAKEOVER",False,False)),
 ("If the payee was saved as a beneficiary by this customer 15 minutes ago or less, hold it as a social engineering scam and keep checking the rest.",
  {"fact":"counterparty.mins_since_beneficiary_add","op":"lte","value":15}, ("HOLD","SOCIAL_ENGINEERING_SCAM",False,False)),
 ("If the customer's age band is \"60+\", hold it as a social engineering scam and keep checking the rest.",
  {"fact":"event.customer.age_band","op":"eq","value":"60+"}, ("HOLD","SOCIAL_ENGINEERING_SCAM",False,False)),
 ("If the merchant's category is one of \"GAMING\", \"CRYPTO\" or \"GIFT_CARDS\", decline it as card testing and keep checking the rest.",
  {"fact":"event.merchant.category","op":"in","value":["GAMING","CRYPTO","GIFT_CARDS"]}, ("DECLINE","CARD_TESTING",False,False)),
]
bad=0
for text, exp, out in CASES:
    try:
        r = compile_rule(text); got = r["when"]; o = (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"], r["stop"])
    except Exception as e:
        got, o = f"ERR {e}", None
    if got != exp or o != out:
        bad+=1; print("BAD", text[:100], "\n   got", json.dumps(got), o, "\n   exp", json.dumps(exp), out)
print("bad", bad, "of", len(CASES))
