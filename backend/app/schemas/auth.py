"""Pydantic schemas for the customer login endpoints (api/auth.py)."""
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=72)


class LoginResponse(BaseModel):
    customer_id: str
    email: str
