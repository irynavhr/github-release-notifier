from pydantic import BaseModel, EmailStr, field_validator
import re

REPO_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$")


class SubscribeRequest(BaseModel):
    email: EmailStr
    repo: str

    @field_validator("repo")
    @classmethod
    def validate_repo(cls, v: str) -> str:
        if not REPO_PATTERN.match(v):
            raise ValueError("Repository must be in 'owner/repo' format")
        return v


class UnsubscribeRequest(BaseModel):
    email: EmailStr
    repo: str


class SubscriptionResponse(BaseModel):
    id: int
    email: str
    repo: str
    last_seen_tag: str | None
    is_active: bool

    class Config:
        from_attributes = True


class MessageResponse(BaseModel):
    message: str


class ErrorResponse(BaseModel):
    detail: str
