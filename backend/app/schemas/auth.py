import re
from typing import Annotated, Literal
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

def demo_email(value):
    if not isinstance(value, str):
        raise ValueError("Enter a fictional demo email")
    value = value.strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_|~-]{1,64}@(example\.(invalid|com|org|net)|[a-z0-9-]+\.test)", value):
        raise ValueError("Use a fictional address, e.g. name@example.invalid")
    local = value.split("@")[0]
    if local.startswith(".") or local.endswith(".") or ".." in local:
        raise ValueError("Invalid email")
    return value

Email = Annotated[str, BeforeValidator(demo_email)]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Token = Annotated[str, StringConstraints(min_length=32, max_length=200)]
Role = Literal["organisation_admin", "fraud_analyst", "customer"]

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")
class Register(Input):
    email: Email
    password: Password
    name: Name
    organisation_name: Name
class Login(Input):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
class Forgot(Input):
    email: Email
class Reset(Input):
    token: Token
    password: Password
class Profile(Input):
    name: Name
class ChangePassword(Input):
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    password: Password
class Workspace(Input):
    name: Name
class WorkspacePatch(Input):
    name: Name | None = None
    archive: bool = False
    confirm: str | None = Field(default=None,max_length=120)
class Invite(Input):
    email: Email
    role: Role
class InviteAccept(Input):
    token: Token
    name: Name | None = None
    password: Password | None = None
class MemberPatch(Input):
    role: Role | None = None
    revoke: bool = False
class PlatformPatch(Input):
    status: Literal["active","suspended"]
