from pydantic import BaseModel


class UserInfo(BaseModel):
    keycloak_id: str
    email: str
    full_name: str
    role: str
    org_id: str | None = None
    org_name: str | None = None
    dev_mode: bool = False
