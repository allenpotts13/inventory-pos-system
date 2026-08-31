CREATE OR REPLACE VIEW public.vw_usage_last_7d AS
SELECT
    i.name AS item,
    i.category,
    ROUND(
        SUM(
            CASE
                WHEN t.delta_ml < 0::numeric
                THEN -t.delta_ml
                ELSE 0::numeric
            END
        ),
        1
    ) AS used_ml,
    COUNT(
        CASE
            WHEN t.reason = 'sale'::inventory_reason
            THEN 1
            ELSE NULL::integer
        END
    ) AS sale_transactions,
    COUNT(
        CASE
            WHEN t.reason = 'waste'::inventory_reason
            THEN 1
            ELSE NULL::integer
        END
    ) AS waste_transactions
FROM inventory_transactions t
JOIN inventory_items i
    ON i.id = t.inventory_item_id
WHERE t.ts >= (NOW() - INTERVAL '7 days')
GROUP BY
    i.id,
    i.name,
    i.category
ORDER BY
    ROUND(
        SUM(
            CASE
                WHEN t.delta_ml < 0::numeric
                THEN -t.delta_ml
                ELSE 0::numeric
            END
        ),
        1
    ) DESC;

CREATE OR REPLACE VIEW public.vw_bar_products_with_recipes AS
SELECT
    bp.id,
    bp.name,
    bp.price_cents,
    bp.category,
    bp.description,
    bp.is_active,
    COUNT(r.inventory_item_id) AS ingredient_count,
    STRING_AGG(
        ii.name,
        ', '::text
        ORDER BY r.role, ii.name
    ) AS ingredients
FROM bar_products bp
LEFT JOIN recipes r
    ON bp.id = r.bar_product_id
LEFT JOIN inventory_items ii
    ON r.inventory_item_id = ii.id
WHERE bp.is_active = TRUE
GROUP BY
    bp.id,
    bp.name,
    bp.price_cents,
    bp.category,
    bp.description,
    bp.is_active
ORDER BY
    bp.name;

CREATE OR REPLACE VIEW public.vw_inventory_status AS
SELECT
    id,
    name,
    category,
    ROUND(current_qty_ml, 1) AS qty_ml,
    ROUND(current_qty_ml / 750.0, 2) AS approx_750ml_bottles,
    ROUND(current_qty_ml / 355.0, 2) AS approx_12oz_cans,
    par_level_ml,
    CASE
        WHEN par_level_ml IS NOT NULL
             AND current_qty_ml < par_level_ml
        THEN TRUE
        ELSE FALSE
    END AS below_par,
    supplier,
    updated_at
FROM inventory_items i;

CREATE OR REPLACE VIEW public.vw_member_accounts AS
SELECT
    m.id,
    (
        m.first_name::text
        || ' '::text
        || m.last_name::text
    )
    ||
    CASE
        WHEN m.membership_type::text = 'Patch'::text
             AND m.road_name IS NOT NULL
        THEN
            ' ('::text
            || m.road_name::text
            || ')'::text
        ELSE
            ''::text
    END AS display_name,
    ma.current_balance,
    ma.credit_limit,
    CASE
        WHEN ma.current_balance <= ma.credit_limit
        THEN 'Good Standing'::text
        ELSE 'Over Limit'::text
    END AS account_status,
    ma.last_payment
FROM member m
JOIN member_account ma
    ON m.id = ma.member_id
WHERE m.active = TRUE;


CREATE OR REPLACE VIEW public.vw_monthly_top_products AS

WITH base AS (

    WITH item_rollup AS (
        SELECT
            DATE_TRUNC(
                'month'::text,
                s.ts AT TIME ZONE 'America/Chicago'::text
            )::date AS sale_month,

            p.category,
            p.id AS product_id,
            p.name AS product_name,

            SUM(
                COALESCE(si.qty, 0::numeric)
            ) AS units_sold,

            SUM(
                COALESCE(si.qty, 0::numeric)
                * COALESCE(si.price_cents, 0)::numeric
                * COALESCE(si.size_mult, 1.0)
                * COALESCE(si.spirit_mult, 1.0)
                * COALESCE(si.mixer_mult, 1.0)
            )::bigint AS revenue_cents

        FROM bar_sales s

        JOIN bar_sale_items si
            ON si.sale_id = s.id

        JOIN bar_products p
            ON p.id = si.bar_product_id

        GROUP BY
            DATE_TRUNC(
                'month'::text,
                s.ts AT TIME ZONE 'America/Chicago'::text
            )::date,
            p.category,
            p.id,
            p.name
    ),

    ranked AS (
        SELECT
            item_rollup.sale_month,
            item_rollup.category,
            item_rollup.product_id,
            item_rollup.product_name,
            item_rollup.units_sold,
            item_rollup.revenue_cents,

            ROW_NUMBER() OVER (
                PARTITION BY
                    item_rollup.sale_month,
                    item_rollup.category
                ORDER BY
                    item_rollup.revenue_cents DESC
            ) AS rn

        FROM item_rollup
    )

    SELECT
        ranked.sale_month,
        ranked.category,
        ranked.product_id,
        ranked.product_name,
        ranked.units_sold,
        ranked.revenue_cents,
        ranked.revenue_cents::numeric / 100.0 AS revenue_dollars

    FROM ranked

    WHERE ranked.rn <= 5

    ORDER BY
        ranked.sale_month DESC,
        ranked.category,
        ranked.revenue_cents DESC
),

category_totals AS (
    SELECT
        base.sale_month,
        base.category,
        SUM(base.revenue_cents) AS category_revenue
    FROM base
    GROUP BY
        base.sale_month,
        base.category
)

SELECT
    b.sale_month,
    b.category,
    b.product_id,
    b.product_name,
    b.units_sold,
    b.revenue_cents,
    b.revenue_dollars,
    ct.category_revenue,

    ROUND(
        b.revenue_cents::numeric
        / ct.category_revenue
        * 100::numeric,
        2
    ) AS pct_of_category

FROM base b

JOIN category_totals ct
    ON ct.sale_month = b.sale_month
   AND ct.category = b.category;

CREATE OR REPLACE VIEW public.vw_stock AS
SELECT
    id AS product_id,
    name,

    ROUND(
        current_qty_ml
        /
        CASE
            WHEN base_unit = 'ml'::text
            THEN 1
            ELSE 355
        END::numeric,
        2
    ) AS on_hand,

    ROUND(
        par_level_ml
        /
        CASE
            WHEN base_unit = 'ml'::text
            THEN 1
            ELSE 355
        END::numeric,
        2
    ) AS par_level

FROM inventory_items ii

ORDER BY
    name;