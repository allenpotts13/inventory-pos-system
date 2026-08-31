# src/models/products.py
"""
Pydantic models for POS product data.
"""

from typing import Optional

from pydantic import BaseModel


class Product(BaseModel):
    id: int
    name: str
    size_ml: Optional[int] = None
    unit: Optional[str] = None
    category: Optional[str] = None
    cost_per_unit: float
    price_per_unit: float
    active: bool