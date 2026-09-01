"""
Bar management API endpoints.

Handles bar products, pricing, recipes,
and bar sales operations.
"""

from fastapi import APIRouter, Depends, HTTPException, Request

from src.rate_limit import READ_LIMIT, TRANSACTION_LIMIT, WRITE_LIMIT, limiter

from src.auth import get_api_key
from src.database import run_query, transaction
from src.models.bar import (
    BarProduct,
    BarSale,
    PriceUpdate,
    Recipe,
)


router = APIRouter(
    tags=["Bar"],
    dependencies=[Depends(get_api_key)],
)

@router.get("/bar/products")
@limiter.limit(READ_LIMIT)
async def get_bar_products(request: Request):
    """Get all bar products with recipes"""
    try:
        result = run_query("SELECT * FROM vw_bar_products_with_recipes", fetchall=True)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/bar/products/{product_id}")
@limiter.limit(READ_LIMIT)
async def get_bar_product(request: Request, product_id: int):
    """Get specific bar product with recipe details"""
    try:
        product = run_query("SELECT * FROM bar_products WHERE id = %s", (product_id,), fetchone=True)
        if not product:
            raise HTTPException(status_code=404, detail="Bar product not found")
        
        recipe = run_query("""
            SELECT r.*, ii.name as ingredient_name, ii.category as ingredient_category
            FROM recipes r
            JOIN inventory_items ii ON r.inventory_item_id = ii.id
            WHERE r.bar_product_id = %s
            ORDER BY r.role, ii.name
        """, (product_id,), fetchall=True)
        
        return {
            "product": product,
            "recipe": recipe
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/bar/products")
@limiter.limit(WRITE_LIMIT)
async def create_bar_product(request: Request, product: BarProduct):
    """Create new bar product"""
    try:
        result = run_query(
            """INSERT INTO bar_products (name, price_cents, category, description, is_active)
               VALUES (%s, %s, %s, %s, %s) RETURNING id""",
            (product.name, product.price_cents, product.category, product.description, product.is_active),
            fetchone=True
        )
        return {"id": result["id"], "message": "Bar product created successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/bar/products/{product_id}")
@limiter.limit(WRITE_LIMIT)
async def update_bar_product(request: Request, product_id: int, product: BarProduct):
    """Update existing bar product (including price)"""
    try:
        # First check if product exists
        existing = run_query("SELECT id FROM bar_products WHERE id = %s", (product_id,), fetchone=True)
        if not existing:
            raise HTTPException(status_code=404, detail="Bar product not found")
        
        # Update the product
        run_query(
            """UPDATE bar_products 
               SET name = %s, price_cents = %s, category = %s, description = %s, is_active = %s
               WHERE id = %s""",
            (product.name, product.price_cents, product.category, product.description, product.is_active, product_id)
        )
        return {"message": "Bar product updated successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@router.patch("/bar/products/{product_id}/price")
@limiter.limit(WRITE_LIMIT)
async def update_bar_product_price(request: Request, product_id: int, price_update: PriceUpdate):
    """Update only the price of a bar product"""
    try:
        # Check if product exists
        existing = run_query("SELECT id FROM bar_products WHERE id = %s", (product_id,), fetchone=True)
        if not existing:
            raise HTTPException(status_code=404, detail="Bar product not found")
        
        # Update just the price
        run_query("UPDATE bar_products SET price_cents = %s WHERE id = %s", (price_update.price_cents, product_id))
        return {"message": f"Price updated to ${price_update.price_cents/100:.2f}"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/bar/recipes")
@limiter.limit(WRITE_LIMIT)
async def create_recipe(request: Request, recipe: Recipe):
    """Create recipe for a bar product"""
    try:
        run_query(
            """INSERT INTO recipes (bar_product_id, inventory_item_id, qty_ml, role, notes)
               VALUES (%s, %s, %s, %s::recipe_role, %s)
               ON CONFLICT (bar_product_id, inventory_item_id) 
               DO UPDATE SET qty_ml = EXCLUDED.qty_ml, role = EXCLUDED.role, notes = EXCLUDED.notes""",
            (recipe.bar_product_id, recipe.inventory_item_id, recipe.qty_ml, recipe.role, recipe.notes)
        )
        return {"message": "Recipe created/updated successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/bar/sales")
@limiter.limit(TRANSACTION_LIMIT)
async def create_bar_sale(request: Request, sale: BarSale):
    """Create bar sale with automatic inventory depletion atomically."""
    try:
        if not sale.items:
            raise HTTPException(
                status_code=400,
                detail="Sale must contain at least one item",
            )

        product_ids = list(
            {item.bar_product_id for item in sale.items}
        )

        with transaction() as (conn, cursor):
            cursor.execute(
                """
                SELECT id, price_cents
                FROM bar_products
                WHERE id = ANY(%s)
                """,
                (product_ids,),
            )

            products_rows = cursor.fetchall() or []

            price_map = {
                row["id"]: row["price_cents"]
                for row in products_rows
            }

            missing_products = [
                product_id
                for product_id in product_ids
                if product_id not in price_map
            ]

            if missing_products:
                raise HTTPException(
                    status_code=404,
                    detail=(
                        "One or more bar products were not found: "
                        f"{missing_products}"
                    ),
                )

            total_cents = 0

            for item in sale.items:
                total_cents += (
                    price_map[item.bar_product_id]
                    * item.qty
                )

            cursor.execute(
                """
                INSERT INTO bar_sales (
                    member_id,
                    subtotal_cents,
                    tax_cents,
                    total_cents,
                    payment_method
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    sale.member_id,
                    total_cents,
                    0,
                    total_cents,
                    sale.payment_method,
                ),
            )

            sale_result = cursor.fetchone()

            if not sale_result:
                raise HTTPException(
                    status_code=500,
                    detail="Failed to create bar sale",
                )

            sale_id = sale_result["id"]

            for item in sale.items:
                unit_price_cents = price_map[item.bar_product_id]

                cursor.execute(
                    """
                    INSERT INTO bar_sale_items (
                        sale_id,
                        bar_product_id,
                        qty,
                        size_mult,
                        spirit_mult,
                        mixer_mult,
                        price_cents,
                        notes
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        sale_id,
                        item.bar_product_id,
                        item.qty,
                        item.size_mult,
                        item.spirit_mult,
                        item.mixer_mult,
                        unit_price_cents,
                        item.notes,
                    ),
                )

        return {
            "success": True,
            "sale_id": sale_id,
            "total_cents": total_cents,
            "message": "Bar sale recorded successfully",
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e),
        )