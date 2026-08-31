# models/members.py

"""
Pydantic models for member and member-account operations.
"""

from decimal import Decimal
from typing import Optional

from pydantic import BaseModel


class Member(BaseModel):
    id: int
    first_name: str
    last_name: str
    membership_type: str
    road_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    active: bool


class MemberAccount(BaseModel):
    member_id: int
    member_name: str
    current_balance: float
    credit_limit: float
    account_status: str


class MemberPayment(BaseModel):
    member_id: int
    payment_amount: Decimal
    note: Optional[str] = None


class MemberPaymentOut(BaseModel):
    member_name: str
    payment_amount: Decimal
    new_balance: Decimal


class NewMember(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    name: Optional[str] = None
    membership_type: str = "Support"
    road_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    initial_credit_limit: float = 100.00