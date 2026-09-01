# routers/sales.py

"""
Sales API endpoints.

Handles POS sales, member sales, payments,
transaction history, and sale details.
"""

from datetime import date as date_obj, datetime
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from src.rate_limit import READ_LIMIT, TRANSACTION_LIMIT, limiter

from src.auth import get_api_key
from src.database import run_query, transaction
from src.models.sales import MemberSale, Sale


router = APIRouter(
    tags=["Sales"],
    dependencies=[Depends(get_api_key)],
)

@router.post("/sales")
@limiter.limit(TRANSACTION_LIMIT)
async def record_sale(request: Request, sale: Sale):
    """Record a guest sale atomically."""

    if not sale.items:
        raise HTTPException(
            status_code=400,
            detail="Sale must contain at least one item",
        )

    try:
        total_cents = 0

        # Accumulate in integer cents
        for item in sale.items:
            item_cents = round(item.price_per_unit * 100)
            total_cents += item_cents * item.quantity

        with transaction() as (conn, cursor):
            # Record sale header
            cursor.execute(
                """
                INSERT INTO bar_sales (
                    member_id,
                    ts,
                    subtotal_cents,
                    tax_cents,
                    total_cents,
                    payment_method
                )
                VALUES (
                    NULL,
                    CURRENT_TIMESTAMP,
                    %s,
                    0,
                    %s,
                    %s
                )
                RETURNING id
                """,
                (
                    total_cents,
                    total_cents,
                    sale.payment_method,
                ),
            )

            sale_row = cursor.fetchone()

            if not sale_row:
                raise HTTPException(
                    status_code=500,
                    detail="Failed to create sale",
                )

            sale_id = sale_row["id"]

            # Record each sale item
            for item in sale.items:
                item_cents = round(item.price_per_unit * 100)
                spirit_mult = 2.0 if item.is_double else 1.0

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
                    VALUES (
                        %s,
                        %s,
                        %s,
                        %s,
                        %s,
                        %s,
                        %s,
                        %s
                    )
                    """,
                    (
                        sale_id,
                        item.product_id,
                        item.quantity,
                        1.0,
                        spirit_mult,
                        1.0,
                        item_cents,
                        None,
                    ),
                )

        return {
            "success": True,
            "message": "Sale recorded successfully",
            "transaction_id": (
                sale.transaction_id
                or f"GUEST-{sale_id}"
            ),
            "total_amount": total_cents / 100,
            "total_revenue": total_cents / 100,
            "sale_id": sale_id,
        }

    except HTTPException:
        raise

    except Exception as e:
        print(f"Sale recording error: {str(e)}")

        raise HTTPException(
            status_code=500,
            detail=f"Sale failed: {str(e)}",
        )

# Sales Reporting Endpoints

@router.get("/sales/daily")
@limiter.limit(READ_LIMIT)
async def get_daily_sales(request: Request, date: str = None):
    """Get daily sales summary for a specific date (YYYY-MM-DD) or today if not specified"""
    try:
        # Use today's date if not specified
        if date is None:
            target_date = date_obj.today().strftime('%Y-%m-%d')
        else:
            # Validate date format
            try:
                datetime.strptime(date, '%Y-%m-%d')
                target_date = date
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")
        
        # Get daily sales summary
        daily_summary = run_query(
            """SELECT 
                COUNT(*) as transaction_count,
                COALESCE(SUM(total_cents), 0) as total_revenue_cents,
                COALESCE(AVG(total_cents), 0) as avg_transaction_cents
               FROM bar_sales 
               WHERE DATE(ts AT TIME ZONE 'America/Chicago') = %s""",
            (target_date,),
            fetchone=True
        )
        
        # Get payment method breakdown
        payment_breakdown = run_query(
            """SELECT 
                payment_method,
                COUNT(*) as transaction_count,
                SUM(total_cents) as total_cents
               FROM bar_sales 
               WHERE DATE(ts AT TIME ZONE 'America/Chicago') = %s
               GROUP BY payment_method
               ORDER BY total_cents DESC""",
            (target_date,),
            fetchall=True
        ) or []
        
        # Get top products for the day
        top_products = run_query(
            """SELECT 
                bp.name as product_name,
                bp.category,
                SUM(bsi.qty) as total_quantity,
                SUM(bsi.price_cents) as total_revenue_cents
               FROM bar_sale_items bsi
               JOIN bar_sales bs ON bsi.sale_id = bs.id
               JOIN bar_products bp ON bsi.bar_product_id = bp.id
               WHERE DATE(bs.ts AT TIME ZONE 'America/Chicago') = %s
               GROUP BY bp.id, bp.name, bp.category
               ORDER BY total_revenue_cents DESC
               LIMIT 10""",
            (target_date,),
            fetchall=True
        ) or []
        
        return {
            "date": target_date,
            "summary": {
                "transaction_count": daily_summary["transaction_count"] if daily_summary else 0,
                "total_revenue": (daily_summary["total_revenue_cents"] / 100) if daily_summary and daily_summary["total_revenue_cents"] else 0.0,
                "average_transaction": (daily_summary["avg_transaction_cents"] / 100) if daily_summary and daily_summary["avg_transaction_cents"] else 0.0
            },
            "payment_methods": [
                {
                    "method": pm["payment_method"],
                    "transaction_count": pm["transaction_count"],
                    "total_revenue": pm["total_cents"] / 100
                }
                for pm in payment_breakdown
            ],
            "top_products": [
                {
                    "product_name": tp["product_name"],
                    "category": tp["category"],
                    "quantity_sold": float(tp["total_quantity"]),
                    "revenue": tp["total_revenue_cents"] / 100
                }
                for tp in top_products
            ]
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/sales/monthly")
@limiter.limit(READ_LIMIT)
async def get_monthly_sales(
    request: Request, 
    year: int = None, 
    month: int = None
):
    """Get monthly sales summary for a specific year/month or current month if not specified"""
    try:
        # Default to current month
        today = date_obj.today()
        target_year = year or today.year
        target_month = month or today.month

        if not (1 <= target_month <= 12):
            raise HTTPException(status_code=400, detail="Month must be between 1 and 12")

        # Build [start, end) range for the month (Chicago local)
        start = date_obj(target_year, target_month, 1)
        if target_month == 12:
            end = date_obj(target_year + 1, 1, 1)
        else:
            end = date_obj(target_year, target_month + 1, 1)

        # Monthly summary
        monthly_summary = run_query(
            """
            SELECT
                COUNT(*) as transaction_count,
                COALESCE(SUM(total_cents), 0) as total_revenue_cents,
                COALESCE(AVG(total_cents), 0) as avg_transaction_cents,
                COUNT(DISTINCT DATE(ts AT TIME ZONE 'America/Chicago')) as active_days
            FROM bar_sales
            WHERE (ts AT TIME ZONE 'America/Chicago') >= %s
              AND (ts AT TIME ZONE 'America/Chicago') <  %s
            """,
            (start, end),
            fetchone=True
        )

        # Daily breakdown for the month (Chicago local date)
        daily_breakdown = run_query(
            """
            SELECT
                DATE(ts AT TIME ZONE 'America/Chicago') as sale_date,
                COUNT(*) as transaction_count,
                SUM(total_cents) as total_cents
            FROM bar_sales
            WHERE (ts AT TIME ZONE 'America/Chicago') >= %s
              AND (ts AT TIME ZONE 'America/Chicago') <  %s
            GROUP BY 1
            ORDER BY sale_date
            """,
            (start, end),
            fetchall=True
        ) or []

        # Payment method breakdown
        payment_breakdown = run_query(
            """
            SELECT
                payment_method,
                COUNT(*) as transaction_count,
                SUM(total_cents) as total_cents
            FROM bar_sales
            WHERE (ts AT TIME ZONE 'America/Chicago') >= %s
              AND (ts AT TIME ZONE 'America/Chicago') <  %s
            GROUP BY payment_method
            ORDER BY total_cents DESC
            """,
            (start, end),
            fetchall=True
        ) or []

        # Top products (Chicago month range)
        top_products = run_query(
            """
            SELECT
                bp.name as product_name,
                bp.category,
                SUM(bsi.qty) as total_quantity,
                SUM(bsi.price_cents) as total_revenue_cents
            FROM bar_sale_items bsi
            JOIN bar_sales bs ON bsi.sale_id = bs.id
            JOIN bar_products bp ON bsi.bar_product_id = bp.id
            WHERE (bs.ts AT TIME ZONE 'America/Chicago') >= %s
              AND (bs.ts AT TIME ZONE 'America/Chicago') <  %s
            GROUP BY bp.id, bp.name, bp.category
            ORDER BY total_revenue_cents DESC
            LIMIT 10
            """,
            (start, end),
            fetchall=True
        ) or []

        return {
            "year": target_year,
            "month": target_month,
            "summary": {
                "transaction_count": monthly_summary["transaction_count"] if monthly_summary else 0,
                "total_revenue": (monthly_summary["total_revenue_cents"] / 100) if monthly_summary else 0.0,
                "average_transaction": (monthly_summary["avg_transaction_cents"] / 100) if monthly_summary else 0.0,
                "active_days": monthly_summary["active_days"] if monthly_summary else 0
            },
            "daily_breakdown": [
                {"date": str(day["sale_date"]), "transaction_count": day["transaction_count"], "revenue": day["total_cents"] / 100}
                for day in daily_breakdown
            ],
            "payment_methods": [
                {"method": pm["payment_method"], "transaction_count": pm["transaction_count"], "total_revenue": pm["total_cents"] / 100}
                for pm in payment_breakdown
            ],
            "top_products": [
                {"product_name": tp["product_name"], "category": tp["category"], "quantity_sold": float(tp["total_quantity"]), "revenue": tp["total_revenue_cents"] / 100}
                for tp in top_products
            ]
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/sales/transactions/{sale_id}")
@limiter.limit(READ_LIMIT)
async def get_transaction_details(request: Request, sale_id: int):
    """
    Get a sale and all line items associated with it.
    """

    sale = run_query(
        """
        SELECT
            bs.id,
            bs.ts,
            bs.payment_method,
            bs.total_cents,
            bs.member_id,
            CASE
                WHEN bs.member_id IS NULL THEN 'Guest'
                ELSE CONCAT(m.first_name, ' ', m.last_name)
            END AS customer_name
        FROM bar_sales bs
        LEFT JOIN member m
            ON bs.member_id = m.id
        WHERE bs.id = %s
        """,
        (sale_id,),
        fetchone=True
    )

    if not sale:
        raise HTTPException(
            status_code=404,
            detail="Transaction not found"
        )

    items = run_query(
        """
        SELECT
            bsi.id,
            bsi.qty,
            bsi.price_cents,
            bsi.size_mult,
            bsi.spirit_mult,
            bsi.mixer_mult,
            bsi.notes,
            bp.id AS product_id,
            bp.name AS product_name,
            bp.category
        FROM bar_sale_items bsi
        JOIN bar_products bp
            ON bp.id = bsi.bar_product_id
        WHERE bsi.sale_id = %s
        ORDER BY bsi.id
        """,
        (sale_id,),
        fetchall=True
    ) or []

    return {
        "id": sale["id"],
        "timestamp": sale["ts"],
        "payment_method": sale["payment_method"],
        "member_id": sale["member_id"],
        "customer_name": sale["customer_name"],
        "sale_type": (
            "Member Tab"
            if sale["member_id"] is not None
            else "Guest Sale"
        ),
        "total": float(sale["total_cents"] or 0) / 100,
        "items": [
            {
                "id": item["id"],
                "product_id": item["product_id"],
                "product_name": item["product_name"],
                "category": item["category"],
                "quantity": float(item["qty"]),
                "unit_price": float(item["price_cents"]) / 100,
                "line_total": (
                    float(item["price_cents"])
                    * float(item["qty"])
                    / 100
                ),
                "is_double": float(item["spirit_mult"]) > 1,
                "notes": item["notes"],
            }
            for item in items
        ],
    }

@router.get("/activity")
@limiter.limit(READ_LIMIT)
async def get_activity_ledger(
    request: Request,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    member_id: Optional[int] = None,
    activity_type: Optional[str] = None,
    payment_method: Optional[str] = None,
    limit: int = 100
):
    """
    Return a unified activity ledger containing:
    - Guest sales
    - Member tab sales
    - Member payments
    """

    if limit < 1:
        limit = 1
    elif limit > 500:
        limit = 500

    query = """
        WITH activity AS (

            -- Sales
            SELECT
                bs.ts AS activity_ts,
                bs.id AS source_id,
                'sale'::text AS source,
                bs.member_id,

                CASE
                    WHEN bs.member_id IS NULL THEN 'Guest'
                    ELSE CONCAT(m.first_name, ' ', m.last_name)
                END AS customer_name,

                CASE
                    WHEN bs.member_id IS NULL THEN 'Guest Sale'
                    ELSE 'Member Sale'
                END AS activity_type,

                bs.payment_method,
                COALESCE(bs.total_cents, 0)::numeric / 100.0
                    AS amount

            FROM bar_sales bs

            LEFT JOIN member m
                ON m.id = bs.member_id


            UNION ALL


            -- Member payments
            SELECT
                mp.ts AS activity_ts,
                mp.id AS source_id,
                'payment'::text AS source,
                mp.member_id,

                CONCAT(m.first_name, ' ', m.last_name)
                    AS customer_name,

                'Tab Payment'::text AS activity_type,

                mp.payment_method,

                -1 * mp.amount
                    AS amount

            FROM member_payments mp

            JOIN member m
                ON m.id = mp.member_id
        )

        SELECT
            activity_ts,
            source_id,
            source,
            member_id,
            customer_name,
            activity_type,
            payment_method,
            amount

        FROM activity

        WHERE 1 = 1
    """

    params = []

    if start_date:
        try:
            date_obj.fromisoformat(start_date)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid start_date. Use YYYY-MM-DD."
            )

        query += """
            AND DATE(
                activity_ts AT TIME ZONE 'America/Chicago'
            ) >= %s
        """

        params.append(start_date)

    if end_date:
        try:
            date_obj.fromisoformat(end_date)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid end_date. Use YYYY-MM-DD."
            )

        query += """
            AND DATE(
                activity_ts AT TIME ZONE 'America/Chicago'
            ) <= %s
        """

        params.append(end_date)

    if member_id is not None:
        query += " AND member_id = %s"
        params.append(member_id)

    if activity_type:
        query += " AND LOWER(activity_type) = LOWER(%s)"
        params.append(activity_type)

    if payment_method:
        query += " AND LOWER(payment_method) = LOWER(%s)"
        params.append(payment_method)

    query += """
        ORDER BY activity_ts DESC
        LIMIT %s
    """

    params.append(limit)

    rows = run_query(
        query,
        tuple(params),
        fetchall=True
    ) or []

    return [
        {
            "timestamp": row["activity_ts"],
            "source_id": row["source_id"],
            "source": row["source"],
            "member_id": row["member_id"],
            "customer_name": row["customer_name"],
            "activity_type": row["activity_type"],
            "payment_method": row["payment_method"],
            "amount": float(row["amount"] or 0),
        }
        for row in rows
    ]


    
@router.post("/sales/member")
@limiter.limit(TRANSACTION_LIMIT)
async def record_member_sale(request: Request, sale: MemberSale):
    """Record a member sale and update the member tab atomically."""

    if not sale.items:
        raise HTTPException(
            status_code=400,
            detail="Sale must contain at least one item",
        )

    try:
        total_cents = 0

        for item in sale.items:
            item_cents = round(item.price_per_unit * 100)
            total_cents += item_cents * item.quantity

        with transaction() as (conn, cursor):
            member_name = "Guest"
            new_balance = None

            # Validate and lock member account for tab/credit sales
            if sale.member_id:
                cursor.execute(
                    """
                    SELECT
                        m.first_name,
                        m.last_name,
                        ma.current_balance
                    FROM member m
                    JOIN member_account ma
                        ON ma.member_id = m.id
                    WHERE m.id = %s
                    FOR UPDATE
                    """,
                    (sale.member_id,),
                )

                member = cursor.fetchone()

                if not member:
                    raise HTTPException(
                        status_code=404,
                        detail="Member account not found",
                    )

                member_name = (
                    f"{member['first_name']} "
                    f"{member['last_name']}"
                )

            # Record sale
            cursor.execute(
                """
                INSERT INTO bar_sales (
                    member_id,
                    ts,
                    subtotal_cents,
                    tax_cents,
                    total_cents,
                    payment_method
                )
                VALUES (%s, CURRENT_TIMESTAMP, %s, 0, %s, %s)
                RETURNING id
                """,
                (
                    sale.member_id,
                    total_cents,
                    total_cents,
                    sale.payment_method,
                ),
            )

            sale_row = cursor.fetchone()

            if not sale_row:
                raise HTTPException(
                    status_code=500,
                    detail="Failed to create sale",
                )

            sale_id = sale_row["id"]

            # Record sale items
            for item in sale.items:
                item_cents = round(item.price_per_unit * 100)
                spirit_mult = 2.0 if item.is_double else 1.0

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
                        item.product_id,
                        item.quantity,
                        1.0,
                        spirit_mult,
                        1.0,
                        item_cents,
                        None,
                    ),
                )

            # Add tab/credit sale to amount owed
            if (
                sale.member_id
                and sale.payment_method.lower() in ["tab", "credit"]
            ):
                cursor.execute(
                    """
                    UPDATE member_account
                    SET current_balance =
                        current_balance + %s
                    WHERE member_id = %s
                    RETURNING current_balance
                    """,
                    (
                        Decimal(total_cents) / Decimal("100"),
                        sale.member_id,
                    ),
                )

                updated = cursor.fetchone()

                if not updated:
                    raise HTTPException(
                        status_code=500,
                        detail="Failed to update member balance",
                    )

                new_balance = float(
                    updated["current_balance"]
                )

        return {
            "success": True,
            "message": "Member sale recorded successfully",
            "transaction_id": (
                sale.transaction_id
                or f"MEMBER-{sale_id}"
            ),
            "total_amount": total_cents / 100,
            "total_revenue": total_cents / 100,
            "member_id": sale.member_id,
            "member_name": member_name,
            "new_balance": new_balance,
            "sale_id": sale_id,
        }

    except HTTPException:
        raise

    except Exception as e:
        print(f"Member sale recording error: {str(e)}")

        raise HTTPException(
            status_code=500,
            detail=f"Member sale failed: {str(e)}",
        )