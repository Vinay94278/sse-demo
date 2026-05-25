"""
schemas.py
----------
Pydantic models for request validation and response serialisation.
Keeping models in one place makes API contracts easy to audit.
"""

from pydantic import BaseModel, Field


class SessionResponse(BaseModel):
    session_id: str = Field(..., description="UUID that identifies a user session.")


class MessageRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000, description="User query text.")
    session_id: str = Field(..., description="Session UUID from /session endpoint.")


class ErrorResponse(BaseModel):
    detail: str
