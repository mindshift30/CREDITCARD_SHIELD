from datetime import datetime,timezone
from decimal import Decimal
from typing import Literal,Annotated
from uuid import UUID
from pydantic import BaseModel,ConfigDict,Field,field_validator

class Input(BaseModel):
    model_config=ConfigDict(extra="forbid")

class ExternalContext(Input):
    city_pop:int=Field(ge=1,le=100000000)
    customer_age:int=Field(ge=18,le=120)
    lat:float=Field(ge=-90,le=90,allow_inf_nan=False)
    long:float=Field(ge=-180,le=180,allow_inf_nan=False)
    merch_lat:float=Field(ge=-90,le=90,allow_inf_nan=False)
    merch_long:float=Field(ge=-180,le=180,allow_inf_nan=False)

class Event(Input):
    event_key:str=Field(min_length=4,max_length=100,pattern=r"^(sim|synthetic)-[A-Za-z0-9_-]+$")
    event_time:datetime
    card_id:UUID
    merchant_id:UUID
    device_id:UUID
    amount:Decimal=Field(gt=0,max_digits=18,decimal_places=2)
    currency:Literal["INR","USD","EUR"]="INR"
    channel:Literal["online","pos","atm"]
    location:Literal["fictional-local","fictional-remote","fictional-new"]
    external:ExternalContext|None=None

    @field_validator("event_time")
    @classmethod
    def utc(cls,v):
        if v.tzinfo is None: raise ValueError("Timestamp needs timezone")
        return v.astimezone(timezone.utc)

class Simulate(Input):
    card_id:UUID
    merchant_id:UUID
    device_id:UUID
    count:int=Field(default=1,ge=1,le=20)
    scenario:Literal["normal","high_value","unusual"]="normal"
    amount:Decimal=Field(gt=0,max_digits=18,decimal_places=2)
    currency:Literal["INR","USD","EUR"]="INR"
    channel:Literal["online","pos","atm"]="pos"
    location:Literal["fictional-local","fictional-remote","fictional-new"]="fictional-local"
    external:ExternalContext|None=None

class ModelApproval(Input):
    confirm:Literal[True]
