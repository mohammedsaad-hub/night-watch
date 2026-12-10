import json
from app.compiler import compile_rule
P = "If {c}, hold it as mule activity and keep checking the rest."
CASES = [
 ("the total amount of transfers made by the same customer in the 60 minutes before this one is more than 50000", "f.cust_amt_60m"),
 ("the number of transfers or MFS cash-outs of 10000 Taka or more from the same device in the 60 minutes before this event is at least 2", "f.dev_big_60m"),
 ("the number of different customers who logged in or made transfers on the same device in the 60 minutes before this event is 2 or more", "f.dev_people_60m"),
 ("the number of different devices the customer logged in from in the 60 minutes before this event is 3 or more", "f.devices_60m"),
 ("the total of transfers from this account to payees the customer had never paid before in the 90 minutes before this one is at least 30000", "f.out_new_sum_90m"),
 ("the number of different accounts that sent transfers to this payee in the 60 minutes before this one is 4 or more", "f.payers_60m"),
 ("the number of different accounts that sent transfers to this payee in the 15 minutes before this one, including this one, is 3 or more", "f.senders_15m"),
 ("the number of different accounts that sent transfers to the same payee account in the 30 minutes before this one, including this one, is 2 or more", "f.cp_senders_30m"),
 ("the largest card payment on the same card in the 120 minutes before this one, including this one, is more than 20000", "f.card_max_120m"),
 ("the largest card payment on the same card in the 30 minutes before this one is less than 500", "f.card_max_30m"),
 ("the largest transfer from this account in the 60 minutes before this one is 40000 or more", "f.tr_max_60m"),
 ("the account's latest outgoing payment (a transfer, MFS cash-out, card payment or bill payment) was 2 minutes ago or less", "f.mins_since_out"),
 ("the customer changed their device 30 minutes ago or less", "f.mins_since_device_change"),
 ("the customer's latest failed login was 15 minutes ago or less", "f.mins_since_fail"),
 ("the memo of the latest earlier transfer or MFS cash-out from this account contains any of these, ignoring case: \"loan\"", "f.last_out_memo"),
 ("the customer first paid this payee 3 days ago or less", "counterparty.first_seen_days"),
 ("the number of MFS cash-outs from this account in the 10 minutes before this one is 2 or more", "f.cashouts_10m"),
 ("the number of MFS cash-outs by the same customer in the 60 minutes before this one is 3 or more", "f.cash_count_60m"),
 ("the number of bill payments from this account in the 20 minutes before this one is 4 or more", "f.bills_20m"),
 ("the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from this account in the 60 minutes before this one is 5 or more", "f.out_cnt_60m"),
 ("the total of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from this account in the 60 minutes before this one is more than 90000", "f.out_sum_60m"),
 ("the number of card payments on the same card in the 5 minutes before this one is 2 or more", "f.card_cnt_5m"),
 ("the number of card payments on the same card in the 15 minutes before this one is 2 or more", "f.card_txn_15m"),
 ("the number of card payments on the same card in the 30 minutes before this one is 2 or more", "f.card_30m"),
 ("the customer has failed to log in 3 or more times in the 20 minutes before this event", "f.failed_logins_20m"),
 ("the customer has failed to log in 3 or more times in the 50 minutes before this event", "unknown"),
 ("the device the customer most recently moved their account to is \"D-9\"", "f.new_device"),
 ("the transfer is made in the customer's usual city or district", "txn.geo_is_home"),
 ("the account opened 30 days ago or less", "event.customer.account_age_days"),
 ("the customer's average monthly outgoing amount is 0", "event.customer.avg_monthly_out"),
 ("the payee's bank is \"Eastern Bank\"", "event.counterparty.bank"),
 ("the MFS agent is one of \"AG-1\", \"AG-2\"", "event.agent_id"),
 ("the bill is for \"GAS\"", "event.biller_category"),
 ("the event was made from \"Dhaka\"", "event.geo"),
]
bad=0
for c, exp in CASES:
    try:
        w = compile_rule(P.format(c=c))["when"]; f = w.get("fact")
    except Exception as e:
        w = f"ERR {e}"; f = None
    ok = (str(f).startswith("unknown") if exp=="unknown" else f==exp)
    if not ok: bad+=1; print("BAD", exp, "<-", c[:80], "\n   ", json.dumps(w))
print("bad", bad, "of", len(CASES))
