"""Generate fictional chronological events, never using real card data."""
from collections import defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
import random
import csv
import math
from machine_learning.features.shared import extract_features, CHANNELS, CATEGORIES, DEVICES, LOCATIONS

def generate(rows=16000,seed=42):
    rng=random.Random(seed)
    history=defaultdict(list)
    start=datetime(2025,1,1,tzinfo=timezone.utc)
    for i in range(rows):
        t=start+timedelta(seconds=i*90)
        card=f"synthetic-card-{rng.randrange(160):03}"
        amount=round(math.exp(rng.gauss(4.6,0.95)),2)
        amount=max(1,min(amount,10000))
        channel=rng.choices(CHANNELS,[0.45,0.48,0.07])[0]
        cat=rng.choice(CATEGORIES)
        device=rng.choice(DEVICES)
        loc=rng.choices(LOCATIONS,[0.76,0.18,0.06])[0]
        # Simulated risky context is stochastic, not derived from the label.
        if rng.random()<0.065:
            amount=round(amount*rng.uniform(3,9),2)
            loc=rng.choice(LOCATIONS[1:])
        f=extract_features(amount,t,channel,cat,device,loc,history[card])
        z=-4.9+min(f["amount_deviation"],9)*0.5 + (loc=="fictional-new")*1.8 + (channel=="online")*0.7 + (amount>600)*0.8 + min(f["recent_count"],5)*0.25
        fraud=int(rng.random()<1/(1+math.exp(-z)))
        history[card].append((t,amount))
        history[card]=history[card][-20:]
        yield {"transaction_id":f"synthetic-event-{i:06}","timestamp":t.isoformat(),"currency":"INR",
               "customer_id":card.replace("card","customer"),"card_id":card,"merchant_id":f"synthetic-{cat}",
               "device_id":f"synthetic-{device}",**f,"is_fraud":fraud}

def main():
    path=Path(__file__).resolve().parent/"generated"/"synthetic_transactions.csv"
    path.parent.mkdir(parents=True,exist_ok=True)
    data=generate()
    first=next(data)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(first));w.writeheader();w.writerow(first);w.writerows(data)
    print("Generated fictional dataset:",path.name)
if __name__=="__main__":main()
