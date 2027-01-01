"""Single feature contract for synthetic generation and online inference."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math

FEATURE_FIELDS=("amount","hour","channel","merchant_category","device_type","location",
                "amount_deviation","recent_count","seconds_since_previous")
EXTERNAL_FIELDS=("trans_date_trans_time","category","amt","city_pop","customer_age","lat","long","merch_lat","merch_long")
SCHEMA_HASH=hashlib.sha256(json.dumps(FEATURE_FIELDS).encode()).hexdigest()
EXTERNAL_SCHEMA_HASH=hashlib.sha256(",".join(EXTERNAL_FIELDS).encode()).hexdigest()
CHANNELS=("online","pos","atm")
CATEGORIES=("grocery_pos","shopping_net","gas_transport","misc_net")
DEVICES=("mobile","terminal","desktop")
LOCATIONS=("fictional-local","fictional-remote","fictional-new")

def extract_features(amount, timestamp, channel, category, device_type, location, history):
    """history is (timestamp, amount), earlier than the event; at most 20 latest events."""
    if timestamp.tzinfo is None:
        raise ValueError("Timestamp must be timezone-aware")
    timestamp=timestamp.astimezone(timezone.utc)
    amount=float(amount)
    if not math.isfinite(amount) or amount<=0:
        raise ValueError("Invalid amount")
    prior=sorted(((t,float(a)) for t,a in history if t<timestamp),reverse=True)[:20]
    mean=sum(a for _,a in prior)/len(prior) if prior else amount
    result={"amount":amount,"hour":timestamp.hour,"channel":channel,"merchant_category":category,
            "device_type":device_type,"location":location,
            "amount_deviation":abs(amount-mean)/max(mean,1.0),
            "recent_count":sum(t>=timestamp-timedelta(hours=1) for t,_ in prior),
            "seconds_since_previous":min((timestamp-prior[0][0]).total_seconds(),86400*30) if prior else 86400*30}
    if set(result)!=set(FEATURE_FIELDS):
        raise ValueError("Feature contract mismatch")
    return result

def policy(score, low=30, medium=60, high=80):
    if score is None or not math.isfinite(score) or not 0<=score<=100:
        return "unavailable","simulated_review"
    rounded=round(score)
    if rounded<=low:return "low","simulated_approve"
    if rounded<=medium:return "medium","simulated_verify"
    if rounded<=high:return "high","simulated_hold_review"
    return "critical","simulated_block_urgent_review"
