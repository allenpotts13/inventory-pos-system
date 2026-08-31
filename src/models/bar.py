# src/models/bar.py
"""
Pydantic models for bar products, recipes, pricing, and bar sales.
"""

from typing import List, Optional

from pydantic import BaseModel

class BarProduct(BaseModel):
    name: str
    price_cents: int
    category: str = "drinks"
    description: Optional[str] = None
    is_active: bool = True

class Recipe(BaseModel):
    bar_product_id: int
    inventory_item_id: int
    qty_ml: float
    role: str = "other"  # spirit, mixer, garnish, other
    notes: Optional[str] = None

class BarSaleItem(BaseModel):
    bar_product_id: int
    qty: float = 1.0
    size_mult: float = 1.0      # for 'other' ingredients
    spirit_mult: float = 1.0    # for spirits (double = 2.0)
    mixer_mult: float = 1.0     # for mixers (light = 0.7)
    notes: Optional[str] = None

class BarSale(BaseModel):
    member_id: Optional[int] = None
    items: List[BarSaleItem]
    payment_method: str = "cash"

class PriceUpdate(BaseModel):
    price_cents: int