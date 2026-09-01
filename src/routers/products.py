"""
Product API endpoints.

Handles POS product retrieval, product details,
and product category operations.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from src.rate_limit import READ_LIMIT, limiter

from src.auth import get_api_key
from src.database import run_query
from src.models.products import Product


router = APIRouter(
    tags=["Products"],
    dependencies=[Depends(get_api_key)],
)

@router.get("/categories", response_model=List[str])
@limiter.limit(READ_LIMIT)
async def get_categories(request: Request):
    """Get all product categories"""
    try:
        rows = run_query(
            "SELECT DISTINCT category FROM bar_products WHERE is_active = true AND category IS NOT NULL ORDER BY category",
            fetchall=True
        ) or []
        return [row["category"] for row in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/products", response_model=List[Product])
@limiter.limit(READ_LIMIT)
async def get_products(
    request: Request,
    category: Optional[str] = None, 
    active_only: bool = True
):
    """Get all bar products from PostgreSQL, formatted for POS compatibility"""
    try:
        # Build query based on filters
        base_query = "SELECT id, name, category, price_cents, description, is_active FROM bar_products WHERE 1=1"
        params = []
        
        if active_only:
            base_query += " AND is_active = %s"
            params.append(True)
            
        if category:
            base_query += " AND category = %s"
            params.append(category)
            
        base_query += " ORDER BY name"
        
        rows = run_query(base_query, tuple(params) if params else None, fetchall=True) or []
        
        products = []
        for row in rows:
            # Convert price_cents to price_per_unit (dollars)
            price_per_unit = float(row["price_cents"]) / 100.0 if row["price_cents"] else 0.0
            
            products.append(Product(
                id=row["id"],
                name=row["name"],
                size_ml=None,  # Bar products don't have size_ml, could derive from recipes
                unit="each",   # Default unit for bar products
                category=row["category"],
                cost_per_unit=0.0,  # Could calculate from recipe costs if needed
                price_per_unit=price_per_unit,
                active=bool(row["is_active"])
            ))
        
        return products
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/products/{product_id}", response_model=Product)
@limiter.limit(READ_LIMIT)
async def get_product(request: Request, product_id: int):
    try:
        row = run_query(
            "SELECT id, name, category, price_cents, is_active FROM bar_products WHERE id = %s",
            (product_id,),
            fetchone=True
        )
        if not row:
            raise HTTPException(status_code=404, detail="Product not found")

        price_per_unit = float(row["price_cents"] or 0) / 100.0

        return Product(
            id=row["id"],
            name=row["name"],
            size_ml=None,          # bar_products doesn't store this
            unit="each",           # default
            category=row["category"],
            cost_per_unit=0.0,     # you aren't calculating cost yet
            price_per_unit=price_per_unit,
            active=bool(row["is_active"]),
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))