# routers/inventory.py

"""
Inventory API endpoints.

Handles stock levels, inventory items,
inventory adjustments, and usage reporting.
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request

from src.rate_limit import READ_LIMIT, WRITE_LIMIT, limiter

from src.auth import get_api_key
from src.database import run_query
from src.models.inventory import (
    InventoryItem,
    InventoryTransaction,
    StockLevel,
)


router = APIRouter(
    tags=["Inventory"],
    dependencies=[Depends(get_api_key)],
)

# Inventory Helpers

def apply_inventory_delta(
    inventory_item_id: int,
    delta_ml: float,
    reason: str,
    notes: str = None,
    ref_table: str = None,
    ref_id: int = None,
    user_id: str = None,
):
    """
    Atomically:
      1) updates inventory_items.current_qty_ml += delta_ml
      2) inserts inventory_transactions row
    """
    row = run_query(
        """
        WITH updated AS (
            UPDATE inventory_items
            SET current_qty_ml = current_qty_ml + %s,
                updated_at = NOW()
            WHERE id = %s
                AND current_qty_ml + %s >= 0 
            RETURNING current_qty_ml
        ),
        ins AS (
            INSERT INTO inventory_transactions
                (inventory_item_id, delta_ml, reason, notes, ref_table, ref_id, user_id)
            SELECT %s, %s, %s::inventory_reason, %s, %s, %s, %s
            FROM updated
            RETURNING id
        )
        SELECT
            (SELECT id FROM ins) AS tx_id,
            (SELECT current_qty_ml FROM updated) AS current_qty_ml;
        """,
        (delta_ml, inventory_item_id, delta_ml,
         inventory_item_id, delta_ml, reason, notes, ref_table, ref_id, user_id),
        fetchone=True
    )
    if not row or row["current_qty_ml"] is None or row["tx_id"] is None:
        raise Exception("Inventory item not found or insufficient stock for deduction")
    return row


@router.get("/stock", response_model=List[StockLevel])
@limiter.limit(READ_LIMIT)
async def get_stock_levels(request: Request):
    """Get current stock levels"""
    try:
        rows = run_query("SELECT * FROM vw_stock ORDER BY name", fetchall=True) or []
        
        stock_levels = []
        for row in rows:
            stock_levels.append(StockLevel(
                product_id=row["product_id"],
                name=row["name"],
                on_hand=float(row["on_hand"]),
                par_level=float(row["par_level"] or 0)
            ))
        
        return stock_levels
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/stock/bulk")
@limiter.limit(READ_LIMIT)
async def get_bulk_stock(request: Request):
    """Get stock levels for all active products in a single request - Performance Optimized"""
    try:
        # Get all active bar products
        products = run_query(
            "SELECT id, name FROM bar_products WHERE is_active = true ORDER BY name", 
            fetchall=True
        ) or []
        
        if not products:
            return []
        
        # Build a list of product IDs for batch processing
        product_ids = [p["id"] for p in products]
        
        # Get recipe-based stock calculations for products with recipes
        recipe_stocks = run_query("""
            SELECT 
                r.bar_product_id,
                MIN(FLOOR(ii.current_qty_ml / r.qty_ml)) as max_servings
            FROM recipes r
            JOIN inventory_items ii ON r.inventory_item_id = ii.id
            WHERE r.bar_product_id = ANY(%s) AND ii.current_qty_ml > 0
            GROUP BY r.bar_product_id
        """, (product_ids,), fetchall=True) or []
        
        # Create a lookup dictionary for recipe-based stocks
        recipe_stock_lookup = {row["bar_product_id"]: row["max_servings"] for row in recipe_stocks}
        
        # Get direct inventory matches for products without recipes
        # Create a mapping of clean product names to product IDs
        product_name_mapping = {}
        for product in products:
            clean_name = product["name"].replace("Shot - ", "").strip()
            product_name_mapping[clean_name.lower()] = product["id"]
        
        # Get inventory items that might match products without recipes
        inventory_items = run_query("""
            SELECT LOWER(TRIM(name)) as clean_name, current_qty_ml 
            FROM inventory_items 
            WHERE current_qty_ml > 0
        """, fetchall=True) or []
        
        # Create direct stock lookup
        direct_stock_lookup = {}
        for item in inventory_items:
            clean_name = item["clean_name"]
            if clean_name in product_name_mapping:
                product_id = product_name_mapping[clean_name]
                # Assume standard serving sizes
                product_name = next(p["name"] for p in products if p["id"] == product_id)
                serving_size = 44.0 if "shot" in product_name.lower() else 355.0
                max_servings = int(float(item["current_qty_ml"]) / serving_size)
                direct_stock_lookup[product_id] = max_servings
        
        # Build the final stock response
        stock_levels = []
        for product in products:
            product_id = product["id"]
            
            # Check recipe-based stock first
            if product_id in recipe_stock_lookup:
                max_servings = recipe_stock_lookup[product_id]
            # Then check direct inventory match
            elif product_id in direct_stock_lookup:
                max_servings = direct_stock_lookup[product_id]
            else:
                # No stock available
                max_servings = 0
            
            stock_levels.append(StockLevel(
                product_id=product["id"],
                name=product["name"],
                on_hand=float(max_servings),
                par_level=10.0  # Default par level
            ))
        
        return stock_levels
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get bulk stock: {str(e)}")

@router.get("/stock/{product_id}")
@limiter.limit(READ_LIMIT)
async def get_product_stock(request: Request, product_id: int):
    """Get stock level for specific bar product based on recipe ingredients"""
    try:
        # Get bar product info
        product = run_query(
            "SELECT id, name FROM bar_products WHERE id = %s", 
            (product_id,), 
            fetchone=True
        )
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")
        
        # Calculate how many servings can be made based on recipe ingredients
        stock_check = run_query("""
            SELECT 
                MIN(FLOOR(ii.current_qty_ml / r.qty_ml)) as max_servings
            FROM recipes r
            JOIN inventory_items ii ON r.inventory_item_id = ii.id
            WHERE r.bar_product_id = %s AND ii.current_qty_ml > 0
        """, (product_id,), fetchone=True)
        
        if stock_check and stock_check["max_servings"] is not None:
            # Has recipe - use calculated servings
            max_servings = stock_check["max_servings"]
        else:
            # No recipe - try to find direct inventory match by name
            # Clean up the product name for matching
            clean_name = product["name"].replace("Shot - ", "").strip()
            direct_stock = run_query("""
                SELECT current_qty_ml 
                FROM inventory_items 
                WHERE LOWER(TRIM(name)) = LOWER(%s)
            """, (clean_name,), fetchone=True)
            
            if direct_stock and direct_stock["current_qty_ml"]:
                # For direct items, assume standard serving size
                serving_size = 44.0 if "shot" in product["name"].lower() else 355.0  # 44ml shots, 355ml beers/sodas
                max_servings = int(float(direct_stock["current_qty_ml"]) / serving_size)
            else:
                # No recipe and no direct match - show as out of stock
                max_servings = 0
        
        return StockLevel(
            product_id=product["id"],
            name=product["name"],
            on_hand=float(max_servings),
            par_level=10.0  # Default par level
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/inventory/items")
@limiter.limit(READ_LIMIT)
async def get_inventory_items(request: Request):
    """Get all inventory items with current quantities"""
    try:
        result = run_query("SELECT * FROM vw_inventory_status ORDER BY category, name", fetchall=True)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/inventory/items/{item_id}")
@limiter.limit(READ_LIMIT)
async def get_inventory_item(request: Request, item_id: int):
    """Get specific inventory item details"""
    try:
        result = run_query("SELECT * FROM vw_inventory_status WHERE id = %s", (item_id,), fetchone=True)
        if not result:
            raise HTTPException(status_code=404, detail="Inventory item not found")
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/inventory/items")
@limiter.limit(WRITE_LIMIT)
async def create_inventory_item(request: Request, item: InventoryItem):
    """Create new inventory item"""
    try:
        result = run_query(
            """INSERT INTO inventory_items (name, category, current_qty_ml, par_level_ml, cost_cents_per_ml, supplier)
               VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
            (item.name, item.category, item.current_qty_ml, item.par_level_ml, item.cost_cents_per_ml, item.supplier),
            fetchone=True
        )
        return {"id": result["id"], "message": "Inventory item created successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/inventory/low-stock")
@limiter.limit(READ_LIMIT)
async def get_low_stock_items(request: Request):
    """Get items below par level"""
    try:
        result = run_query("SELECT * FROM vw_inventory_status WHERE below_par = true ORDER BY qty_ml ASC", fetchall=True)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/inventory/transactions")
@limiter.limit(WRITE_LIMIT)
async def create_inventory_transaction(request: Request, transaction: InventoryTransaction):
    try:
        row = apply_inventory_delta(
            inventory_item_id=transaction.inventory_item_id,
            delta_ml=float(transaction.delta_ml),
            reason=transaction.reason,               # e.g. 'purchase', 'sale', 'waste', 'adjustment', 'spill'
            notes=transaction.notes,
            ref_table="inventory_api",
            ref_id=None,
            user_id="inventory_api",
        )

        # apply_inventory_delta returns: {"tx_id": ..., "current_qty_ml": ...}
        return {
            "id": row["tx_id"],
            "current_qty_ml": float(row["current_qty_ml"]),
            "message": "Inventory updated and transaction recorded"
        }

    except Exception as e:
        # if you want 404 vs 500, you can detect the "not found" text
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail="Inventory item not found")
        raise HTTPException(status_code=500, detail=msg)


@router.get("/inventory/usage")
@limiter.limit(READ_LIMIT)
async def get_inventory_usage(request: Request):
    """Get inventory usage for last 7 days"""
    try:
        result = run_query("SELECT * FROM vw_usage_last_7d", fetchall=True)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
