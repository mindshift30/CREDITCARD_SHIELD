from collections import Counter
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.permissions import require_roles,tenant_audit
from app.database.session import get_db
from app.models import schema as m
from app.routers.workspaces import lock_org
from app.services import plans,reconstruction

router=APIRouter(tags=["risk intelligence"])
staff=require_roles("organisation_admin","fraud_analyst")


class Approval(BaseModel):
    revision: str | None


@router.get("/autoencoder")
def model(scope=Depends(staff)):
    report=reconstruction.candidate()
    revision=reconstruction.revision(report) if report else None
    return dict(metrics=report,revision=revision,
                enabled=bool(revision and revision==scope.organisation.autoencoder_version))


@router.put("/autoencoder")
def approve(data:Approval,scope=Depends(require_roles("organisation_admin")),db:Session=Depends(get_db)):
    org=lock_org(db,scope)
    plans.check(db,org,True)
    if data.revision is not None:
        report=reconstruction.candidate()
        if not report or reconstruction.revision(report)!=data.revision:
            raise HTTPException(409,"Candidate changed or unavailable. Refresh and review again.")
    org.autoencoder_version=data.revision
    tenant_audit(db,scope,"autoencoder.approved" if data.revision else "autoencoder.disabled",data.revision or org.id)
    db.commit()
    return {"enabled":bool(data.revision)}


def compare(rows,field):
    size=len(rows)//2
    if size<20:
        return None
    recent,prior=[Counter(getattr(r,field) or "unknown" for r in part)
                  for part in (rows[:size],rows[size:2*size])]
    keys=sorted(recent.keys()|prior.keys())
    return dict(distance=sum(abs(recent[k]-prior[k]) for k in keys)/(2*size),
                bins=[dict(label=k,recent=recent[k],prior=prior[k]) for k in keys])


def network(rows):
    nodes=[]
    chosen={}
    for field,kind in [("card_id","Card"),("merchant_id","Merchant"),("device_id","Device")]:
        counts=Counter(getattr(r,field) for r in rows)
        chosen[field]={key for key,_ in counts.most_common(5)}
        nodes.extend(dict(id=f"{kind}-{key}",kind=kind,label=f"{kind} {str(key)[:6]}",count=n)
                     for key,n in counts.most_common(5))
    pairs=Counter()
    for row in rows:
        if row.card_id in chosen["card_id"]:
            for field,kind in [("merchant_id","Merchant"),("device_id","Device")]:
                key=getattr(row,field)
                if key in chosen[field]:
                    pairs[(f"Card-{row.card_id}",f"{kind}-{key}")]+=1
    return dict(nodes=nodes,edges=[dict(source=s,target=t,count=n) for (s,t),n in pairs.items()])


@router.get("/intelligence")
def intelligence(scope=Depends(staff),db:Session=Depends(get_db)):
    org=scope.organisation.id
    t,c=m.Transaction,m.Case
    q=select(t.card_id,t.device_id,t.merchant_id,t.risk_bucket,t.channel,t.location,t.suggested_action,
             t.event_time,c.disposition).outerjoin(c,(c.organisation_id==org)&(c.transaction_id==t.id))
    rows=db.execute(q.where(t.organisation_id==org).order_by(t.event_time.desc(),t.live_sequence.desc()).limit(200)).all()
    places={k:dict(total=0,flags=0) for k in ("fictional-local","fictional-remote","fictional-new","unknown")}
    for r in rows:
        group=places.get(r.location,places["unknown"])
        group["total"]+=1
        group["flags"]+=int(r.suggested_action in ("simulated_hold_review","simulated_block_urgent_review"))
    return dict(sample=len(rows),window=len(rows)//2,places=places,graph=network(rows),
                start=rows[-1].event_time if rows else None,end=rows[0].event_time if rows else None,
                verified=sum(r.disposition in ("legitimate","confirmed_fraud") for r in rows),
                drift={field:compare(rows,field) for field in ("channel","risk_bucket")})
