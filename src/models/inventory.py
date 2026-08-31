# src/models/inventory.py
"""
Pydantic models for inventory items, stock levels, and inventory transactions.
"""

from typing import Optional

from pydantic import BaseModel

class StockLevel(BaseModel):
    product_id: int
    name: str
    on_hand: float
    par_level: float

class InventoryItem(BaseModel):
    name: str
    category: str = "spirits"
    current_qty_ml: float = 0.0
    par_level_ml: Optional[float] = None
    cost_cents_per_ml: Optional[int] = None
    supplier: Optional[str] = None

class InventoryTransaction(BaseModel):
    inventory_item_id: int
    delta_ml: float
    reason: str  # purchase, sale, waste, adjustment, spill
    notes: Optional[str] = None