-- ============================================================
-- Synthetic Demo Data
-- ============================================================

-- ------------------------------------------------------------
-- Inventory Items
-- ------------------------------------------------------------

INSERT INTO inventory_items
    (name, base_unit, current_qty_ml, par_level_ml, cost_cents_per_ml, supplier, category, default_unit_ml)
VALUES
    ('Demo Bourbon', 'ml', 4500, 1500, 4, 'Demo Beverage Supply', 'spirits', 750),
    ('Demo Vodka', 'ml', 3750, 1500, 3, 'Demo Beverage Supply', 'spirits', 750),
    ('Demo Tequila', 'ml', 900, 1500, 4, 'Demo Beverage Supply', 'spirits', 750),
    ('Demo Cola', 'ml', 8500, 3000, 1, 'Demo Beverage Supply', 'mixer', 355),
    ('Demo Lemon-Lime Soda', 'ml', 7200, 3000, 1, 'Demo Beverage Supply', 'mixer', 355),
    ('Demo Ginger Ale', 'ml', 700, 2500, 1, 'Demo Beverage Supply', 'mixer', 355),
    ('Demo Domestic Beer', 'ml', 10650, 3550, 1, 'Demo Beverage Supply', 'beer', 355),
    ('Demo Premium Beer', 'ml', 7100, 3550, 2, 'Demo Beverage Supply', 'beer', 355);


-- ------------------------------------------------------------
-- Bar Products
-- ------------------------------------------------------------

INSERT INTO bar_products
    (name, price_cents, category, description, is_active)
VALUES
    ('Cola', 250, 'Soda', '12 oz cola', TRUE),
    ('Lemon-Lime Soda', 250, 'Soda', '12 oz lemon-lime soda', TRUE),
    ('Bourbon & Cola', 600, 'Mixed Drinks', 'Bourbon with cola', TRUE),
    ('Vodka Soda', 550, 'Mixed Drinks', 'Vodka with lemon-lime soda', TRUE),
    ('Tequila Highball', 650, 'Mixed Drinks', 'Tequila with ginger ale', TRUE),
    ('Domestic Beer', 400, 'Beer', 'Domestic bottled beer', TRUE),
    ('Premium Beer', 500, 'Beer', 'Premium bottled beer', TRUE),
    ('Bourbon Shot', 400, 'Shots', 'Single bourbon shot', TRUE),
    ('Vodka Shot', 350, 'Shots', 'Single vodka shot', TRUE),
    ('Tequila Shot', 400, 'Shots', 'Single tequila shot', TRUE);


-- ------------------------------------------------------------
-- Recipes
-- ------------------------------------------------------------

INSERT INTO recipes
    (bar_product_id, inventory_item_id, qty_ml, role, notes)
VALUES
    (
        (SELECT id FROM bar_products WHERE name = 'Bourbon & Cola'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Bourbon'),
        44,
        'spirit',
        'Standard single pour'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Bourbon & Cola'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Cola'),
        177,
        'mixer',
        'Standard mixer portion'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Vodka Soda'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Vodka'),
        44,
        'spirit',
        'Standard single pour'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Vodka Soda'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Lemon-Lime Soda'),
        177,
        'mixer',
        'Standard mixer portion'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Tequila Highball'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Tequila'),
        44,
        'spirit',
        'Standard single pour'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Domestic Beer'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Domestic Beer'),
        355,
        'other',
        'One 12 oz serving'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Premium Beer'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Premium Beer'),
        355,
        'other',
        'One 12 oz serving'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Tequila Highball'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Ginger Ale'),
        177,
        'mixer',
        'Standard mixer portion'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Cola'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Cola'),
        355,
        'other',
        'One 12 oz can'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Lemon-Lime Soda'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Lemon-Lime Soda'),
        355,
        'other',
        'One 12 oz can'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Bourbon Shot'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Bourbon'),
        44,
        'spirit',
        'Single pour'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Vodka Shot'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Vodka'),
        44,
        'spirit',
        'Single pour'
    ),
    (
        (SELECT id FROM bar_products WHERE name = 'Tequila Shot'),
        (SELECT id FROM inventory_items WHERE name = 'Demo Tequila'),
        44,
        'spirit',
        'Single pour'
    );


-- ------------------------------------------------------------
-- Members
-- ------------------------------------------------------------

INSERT INTO member
    (first_name, last_name, membership_type, road_name, phone, email, active)
VALUES
    ('Alex', 'Carter', 'Patch', 'Northstar', '555-0101', 'alex.carter@example.com', TRUE),
    ('Jordan', 'Brooks', 'Support', NULL, '555-0102', 'jordan.brooks@example.com', TRUE),
    ('Taylor', 'Morgan', 'Prospect', NULL, '555-0103', 'taylor.morgan@example.com', TRUE),
    ('Casey', 'Reed', 'Hangaround', NULL, '555-0104', 'casey.reed@example.com', TRUE);


-- ------------------------------------------------------------
-- Member Accounts
-- ------------------------------------------------------------

INSERT INTO member_account
    (member_id, current_balance, credit_limit)
VALUES
    ((SELECT id FROM member WHERE email = 'alex.carter@example.com'), 0.00, 100.00),
    ((SELECT id FROM member WHERE email = 'jordan.brooks@example.com'), 24.50, 100.00),
    ((SELECT id FROM member WHERE email = 'taylor.morgan@example.com'), 68.75, 100.00),
    ((SELECT id FROM member WHERE email = 'casey.reed@example.com'), 120.00, 100.00);


-- ------------------------------------------------------------
-- Historical Sales
-- ------------------------------------------------------------

INSERT INTO bar_sales
    (member_id, ts, subtotal_cents, tax_cents, total_cents, payment_method)
VALUES
    (
        (SELECT id FROM member WHERE email = 'jordan.brooks@example.com'),
        NOW() - INTERVAL '1 day',
        1000,
        0,
        1000,
        'tab'
    ),
    (
        NULL,
        NOW() - INTERVAL '2 days',
        800,
        0,
        800,
        'cash'
    ),
    (
        (SELECT id FROM member WHERE email = 'taylor.morgan@example.com'),
        NOW() - INTERVAL '3 days',
        1200,
        0,
        1200,
        'tab'
    );


-- ------------------------------------------------------------
-- Historical Sale Items
-- ------------------------------------------------------------

INSERT INTO bar_sale_items
    (sale_id, bar_product_id, qty, size_mult, spirit_mult, mixer_mult, price_cents, notes)
VALUES
    (
        (SELECT id FROM bar_sales ORDER BY id LIMIT 1),
        (SELECT id FROM bar_products WHERE name = 'Premium Beer'),
        2,
        1.0,
        1.0,
        1.0,
        500,
        'Synthetic demo sale'
    ),
    (
        (SELECT id FROM bar_sales ORDER BY id OFFSET 1 LIMIT 1),
        (SELECT id FROM bar_products WHERE name = 'Domestic Beer'),
        2,
        1.0,
        1.0,
        1.0,
        400,
        'Synthetic demo sale'
    ),
    (
        (SELECT id FROM bar_sales ORDER BY id OFFSET 2 LIMIT 1),
        (SELECT id FROM bar_products WHERE name = 'Bourbon & Cola'),
        2,
        1.0,
        1.0,
        1.0,
        600,
        'Synthetic demo sale'
    );


-- ------------------------------------------------------------
-- Example Member Payment
-- ------------------------------------------------------------

INSERT INTO member_payments
    (member_id, amount, note, payment_method, recorded_by)
VALUES
    (
        (SELECT id FROM member WHERE email = 'jordan.brooks@example.com'),
        20.00,
        'Synthetic demo payment',
        'cash',
        'demo_seed'
    );


-- ------------------------------------------------------------
-- Example Inventory Transactions
-- ------------------------------------------------------------

INSERT INTO inventory_transactions
    (inventory_item_id, delta_ml, reason, notes, user_id)
VALUES
    (
        (SELECT id FROM inventory_items WHERE name = 'Demo Bourbon'),
        750,
        'purchase',
        'Synthetic stock delivery',
        'demo_seed'
    ),
    (
        (SELECT id FROM inventory_items WHERE name = 'Demo Ginger Ale'),
        -355,
        'waste',
        'Synthetic damaged can',
        'demo_seed'
    );