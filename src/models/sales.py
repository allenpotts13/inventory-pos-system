# src/models/sales.py
"""
Pydantic models for sales, payments, and transaction operations.
"""

from typing import List, Optional

from pydantic import BaseModel

class SaleItem(BaseModel):
    product_id: int
    quantity: float
    price_per_unit: float
    is_double: Optional[bool] = False

class Sale(BaseModel):
    items: List[SaleItem]
    payment_method: str
    total_amount: float
    transaction_id: Optional[str] = None
    note: Optional[str] = None

class MemberSale(BaseModel):
    member_id: Optional[int] = None
    items: List[SaleItem]
    payment_method: str
    total_amount: float
    transaction_id: Optional[str] = None
    note: Optional[str] = None