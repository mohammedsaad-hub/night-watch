import json
from app.compiler import compile_rule
P = "Decline it as mule activity when {c}. Keep checking the rest."
CASES = [
 ("the number of different MFS agents among this account's MFS cash-outs in the 90 minutes before this event, counting this one, is 3 or more", "f.agents_90m"),
 ("the number of different customers who logged in or made a transfer on the same device in the 60 minutes before this one is 2 or more", "f.dev_people_60m"),
 ("the total amount of the customer's transfers and logins in the 60 minutes before this one is more than 80000", "f.cust_amt_60m"),
 ("the number of earlier card payments with the same card in the 30 minutes before this event (both ends of the window included) is 4 or more", "f.card_30m"),
 ("the number of earlier MFS cash-outs from the same account in the 10 minutes before this event, not counting this one, is at least 2", "f.cashouts_10m"),
 ("the sum of the amounts of earlier transfers from the same account to payees with no first-paid date in the 90 minutes before this one is at least 50000", "f.out_new_sum_90m"),
 ("the number of distinct sending accounts among transfers to the same payee account in the 15 minutes before this one, the current one included, is 3 or more", "f.senders_15m"),
 ("the number of different accounts that paid this payee by transfer in the 60 minutes before this one, not counting this one, is 5 or more", "f.payers_60m"),
 ("the highest amount among earlier transfers from the same account in the 60 minutes before this one is at least 30000", "f.tr_max_60m"),
 ("the number of the customer's failed logins in the 60 minutes before this event is at least 5", "f.failed_logins_60m"),
 ("the number of different devices the customer logged in on in the 60 minutes before this event is at least 3", "f.devices_60m"),
 ("the number of transfers or MFS cash-outs of at least 10000 Taka made from the same device in the 60 minutes before this one is 2 or more", "f.dev_big_60m"),
 ("the number of failed logins on the same device in the 30 minutes before this one is at least 3", "f.dev_fail_30m"),
 ("the number of the same customer's MFS cash-outs in the 60 minutes before this one is at least 4", "f.cash_count_60m"),
 ("the largest card payment with the same card in the 120 minutes before this event, counting this one, is 50000 or more", "f.card_max_120m"),
 ("the total of this account's outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 30 minutes before this one, this one included, is more than 60000", "f.out_sum_30m_inc"),
 ("the total of this account's outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 15 minutes before this one is more than 60000", "f.out_sum_15m"),
 ("the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 25 minutes before this one is 6 or more", "f.out_count_25m"),
 ("the minutes since the latest outgoing payment (transfer, MFS cash-out, card payment or bill payment) from the same account are less than 2", "f.mins_since_out"),
 ("the memo of the latest earlier transfer or MFS cash-out of the same account is missing or null", "f.last_out_memo"),
 ("the method of the customer's latest password reset is \"CALL_CENTER\"", "f.last_reset_method"),
 ("the new device of the customer's latest device change is \"D-77\"", "f.new_device"),
 ("the whole minutes since the customer's latest failed login are 10 or less", "f.mins_since_fail"),
 ("the whole minutes since the customer's latest successful login are 10 or less", "f.mins_since_login"),
 ("the number of card payments of 100 Taka or less with the same card in the 10 minutes before this one is at least 3", "f.small_card_10m"),
 ("the number of different accounts that sent transfers to the same payee in the 30 minutes before this one, including this one, is 3 or more", "f.cp_senders_30m"),
 ("the number of bill payments from the same account in the 20 minutes before this one is at least 3", "f.bills_20m"),
 ("the number of card payments with the same card in the 15 minutes before this one is at least 3", "f.card_txn_15m"),
 ("the customer's failed logins in the 25 minutes before this one number 2 or more", "f.failed_25m"),
 ("the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 60 minutes before this one is at least 8", "f.out_cnt_60m"),
]
bad=0
for c, exp in CASES:
    try: w = compile_rule(P.format(c=c))["when"]; f = w.get("fact")
    except Exception as e: w = f"ERR {e}"; f=None
    if f != exp: bad+=1; print("BAD", exp, "<-", c[:80], "\n   ", json.dumps(w))
print("bad", bad, "of", len(CASES))
