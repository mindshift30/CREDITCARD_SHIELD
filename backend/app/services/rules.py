"""Versioned allowlisted rules; no eval, no arbitrary code, never lower review."""
import math
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator
from sqlalchemy import select,func
from app.models import schema as m

NUMERIC={"amount","hour","amount_deviation","recent_count","seconds_since_previous"}
CATEGORY={"channel":{"online","pos","atm"},"merchant_category":{"grocery_pos","shopping_net","gas_transport","misc_net"},
          "device_type":{"mobile","terminal","desktop"},"location":{"fictional-local","fictional-remote","fictional-new"},
          "currency":{"INR","USD","EUR"}}
ACTIONS={"verify":("medium","simulated_verify"),"hold":("high","simulated_hold_review"),
         "urgent":("critical","simulated_block_urgent_review")}
ORDER={"low":0,"medium":1,"high":2,"critical":3,"unavailable":4}
class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
class Condition(Strict):
    field:str
    operator:Literal["eq","ne","gt","gte","lt","lte"]
    value:float|str
    @model_validator(mode="after")
    def valid(self):
        if self.field in NUMERIC:
            if not isinstance(self.value,(int,float)) or isinstance(self.value,bool) or not math.isfinite(self.value) or self.value<0:raise ValueError("Invalid numeric value")
        elif self.field in CATEGORY:
            if self.operator not in ("eq","ne") or self.value not in CATEGORY[self.field]:raise ValueError("Invalid categorical condition")
        else:raise ValueError("Unknown rule field")
        return self
class Definition(Strict):
    enabled:bool=True
    action:Literal["verify","hold","urgent"]
    conditions:list[Condition]=Field(min_length=1,max_length=8)
class CreateRule(Definition):
    name:str=Field(min_length=1,max_length=80,pattern=r"^[A-Za-z0-9][A-Za-z0-9 _-]*$")
class EditRule(Definition):
    expected_version:int=Field(ge=1)
class Preview(Strict):
    rule:Definition
    event:dict[str,float|str]
    @model_validator(mode="after")
    def valid(self):
        if set(self.event)!=(NUMERIC|CATEGORY.keys()):raise ValueError("Provide all fictional fields")
        for k,v in self.event.items():Condition(field=k,operator="eq",value=v)
        return self

def matches(definition,event):
    for cond in definition.conditions:
        actual=event.get(cond.field);v=cond.value
        if actual is None:return False
        if cond.operator=="eq":ok=actual==v
        elif cond.operator=="ne":ok=actual!=v
        elif cond.operator=="gt":ok=actual>v
        elif cond.operator=="gte":ok=actual>=v
        elif cond.operator=="lt":ok=actual<v
        else:ok=actual<=v
        if not ok:return False
    return True

def latest(db,org):
    maxver=select(m.Rule.name,func.max(m.Rule.version).label("version")).where(m.Rule.organisation_id==org).group_by(m.Rule.name).subquery()
    return db.scalars(select(m.Rule).join(maxver,(m.Rule.name==maxver.c.name)&(m.Rule.version==maxver.c.version))
                      .where(m.Rule.organisation_id==org).order_by(m.Rule.name)).all()

def apply(db,org,row,features):
    event={**features,"currency":row.currency}
    hits=[]
    for rule in latest(db,org):
        definition=Definition.model_validate(rule.definition)
        if not definition.enabled or not matches(definition,event):continue
        db.add(m.RuleHit(organisation_id=org,transaction_id=row.id,rule_id=rule.id))
        bucket,action=ACTIONS[definition.action]
        if ORDER[bucket]>ORDER[row.risk_bucket]:
            row.risk_bucket=bucket;row.suggested_action=action
        hits.append({"name":rule.name,"version":rule.version,"action":definition.action,
            "reason":"All configured fictional conditions matched"})
    return hits
