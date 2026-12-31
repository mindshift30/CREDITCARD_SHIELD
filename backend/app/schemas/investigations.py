from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator

Status = Literal["open","investigating","pending_review","closed"]
Disposition = Literal["confirmed_fraud","legitimate","inconclusive"]

class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

class OpenCase(StrictInput):
    transaction_id: UUID

class Assignment(StrictInput):
    reviewer_id: UUID

class Note(StrictInput):
    text: str = Field(min_length=1,max_length=2000)

class Transition(StrictInput):
    status: Status
    disposition: Disposition | None = None
    reason: str | None = Field(default=None,min_length=1,max_length=2000)
