CREATE OR REPLACE FUNCTION public.fn_bar_sale_items_consume_inventory()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    INSERT INTO inventory_transactions (
        inventory_item_id,
        delta_ml,
        reason,
        ref_table,
        ref_id
    )
    SELECT
        r.inventory_item_id,
        -1.0
        * r.qty_ml
        * NEW.qty
        * CASE r.role
            WHEN 'spirit' THEN NEW.spirit_mult
            WHEN 'mixer' THEN NEW.mixer_mult
            ELSE NEW.size_mult
          END AS delta_ml,
        'sale'::inventory_reason,
        'bar_sale_items',
        NEW.id
    FROM recipes r
    WHERE r.bar_product_id = NEW.bar_product_id;

    RETURN NEW;
END
$function$;


CREATE OR REPLACE FUNCTION public.fn_inv_tx_after_insert()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    UPDATE inventory_items
    SET current_qty_ml = current_qty_ml + NEW.delta_ml,
        updated_at = now()
    WHERE id = NEW.inventory_item_id;

    RETURN NEW;
END
$function$;


CREATE OR REPLACE FUNCTION public.fn_inv_tx_after_update()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    -- Revert the old transaction
    UPDATE inventory_items
    SET current_qty_ml = current_qty_ml - OLD.delta_ml,
        updated_at = now()
    WHERE id = OLD.inventory_item_id;

    -- Apply the updated transaction
    UPDATE inventory_items
    SET current_qty_ml = current_qty_ml + NEW.delta_ml,
        updated_at = now()
    WHERE id = NEW.inventory_item_id;

    RETURN NEW;
END
$function$;


CREATE OR REPLACE FUNCTION public.fn_inv_tx_after_delete()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    UPDATE inventory_items
    SET current_qty_ml = current_qty_ml - OLD.delta_ml,
        updated_at = now()
    WHERE id = OLD.inventory_item_id;

    RETURN OLD;
END
$function$;

CREATE TRIGGER trg_bar_sale_items_consume_inventory
AFTER INSERT ON bar_sale_items
FOR EACH ROW
EXECUTE FUNCTION fn_bar_sale_items_consume_inventory();


CREATE TRIGGER trg_inv_tx_after_insert
AFTER INSERT ON inventory_transactions
FOR EACH ROW
EXECUTE FUNCTION fn_inv_tx_after_insert();


CREATE TRIGGER trg_inv_tx_after_update
AFTER UPDATE ON inventory_transactions
FOR EACH ROW
EXECUTE FUNCTION fn_inv_tx_after_update();


CREATE TRIGGER trg_inv_tx_after_delete
AFTER DELETE ON inventory_transactions
FOR EACH ROW
EXECUTE FUNCTION fn_inv_tx_after_delete();