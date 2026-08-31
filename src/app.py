# src/app.py
"""
PostgreSQL-compatible Streamlit inventory management app
This version works with the cleaned Neon PostgreSQL database
"""
import streamlit as st
import os
import hmac
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import requests
import logging

# Import application modules (PYTHONPATH is set in Docker)
from database import run_query, test_connection
from settings import get_app_password, get_api_config, get_inventory_categories, get_product_categories
from utils import safe_pct, dollars, safe_float, safe_int, clear_caches, logout_widget, session_expired

# Setup logging
logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

# Authentication functions
def check_password(password):
    """Check if the provided password matches the app password"""
    correct_password = get_app_password()
    return hmac.compare_digest(password, correct_password)

def login_form():
    """Display login form and handle authentication"""
    st.title("🔐 Inventory Manager")
    st.write("Please enter the password to access the inventory management system.")
    
    with st.form("login_form"):
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Login")
        
        if submitted:
            if check_password(password):
                st.session_state.authenticated = True
                st.session_state.login_time = datetime.now()
                st.success("✅ Login successful!")
                st.rerun()
            else:
                st.error("❌ Invalid password")

def sidebar():
    """Display sidebar with user info and navigation"""
    with st.sidebar:
        st.title("🍻 Inventory")
        
        if st.session_state.authenticated:
            # Check session expiration
            if hasattr(st.session_state, 'login_time'):
                login_time = st.session_state.login_time
                
                # Check if session expired (8 hour limit)
                if session_expired(login_time, max_hours=8):
                    st.error("🕐 Session expired. Please login again.")
                    for key in ("authenticated", "login_time"):
                        st.session_state.pop(key, None)
                    st.rerun()
                
                st.write(f"**Login:** {login_time.strftime('%H:%M:%S')}")
                
                # Show session time remaining
                remaining = datetime.now() - login_time
                hours_left = 8 - (remaining.total_seconds() / 3600)
                if hours_left > 0:
                    st.caption(f"Session: {hours_left:.1f}h remaining")
            
            # Navigation
            st.markdown("---")
            page = st.selectbox(
                "📋 Select Page:",
                ["📦 Inventory", "💰 Pricing", "🍹 Bar Products", "📋 Recipes", "👥 Members", "🎯 POS Status"],
                key="page_selector"
            )
            
            # Add logout widget
            logout_widget()
            
            return page
        else:
            st.error("❌ Not authenticated")
            return None

# PostgreSQL-compatible functions with caching
@st.cache_data(ttl=30)  # Cache for 30 seconds
def get_inventory_items():
    """Get all inventory items from PostgreSQL (cached)"""
    return run_query("""
        SELECT id, name, base_unit, current_qty_ml, par_level_ml, 
               cost_cents_per_ml, category, supplier, default_unit_ml
        FROM inventory_items 
        ORDER BY category, name
    """, fetchall=True) or []

@st.cache_data(ttl=30)  # Cache for 30 seconds
def get_bar_products():
    """Get all bar products (cached)"""
    return run_query("""
        SELECT id, name, price_cents, category, description, is_active
        FROM bar_products 
        ORDER BY category, name
    """, fetchall=True) or []

@st.cache_data(ttl=60)  # Cache for 1 minute (members change less frequently)
def get_members():
    """Get all members (cached)"""
    return run_query("""
        SELECT id, first_name, last_name, membership_type, active, 
               road_name, phone, email
        FROM member 
        ORDER BY last_name, first_name
    """, fetchall=True) or []

@st.cache_data(ttl=60)  # Cache for 1 minute
def get_member_accounts():
    """Get member account balances (cached)"""
    return run_query("""
        SELECT id, display_name, current_balance, credit_limit, account_status
        FROM vw_member_accounts
        ORDER BY display_name
    """, fetchall=True) or []

@st.cache_data(ttl=30)  # Cache for 30 seconds
def get_low_stock_items():
    """Get items that are below par level (cached)"""
    return run_query("""
        SELECT id, name, current_qty_ml, par_level_ml, category,
               (current_qty_ml / par_level_ml * 100) as stock_percentage
        FROM inventory_items 
        WHERE current_qty_ml < par_level_ml
        ORDER BY stock_percentage ASC
    """, fetchall=True) or []


@st.cache_data(ttl=30)
def get_recent_inventory_transactions(limit: int = 50):
    """Fetch recent inventory transactions for audit/verification."""
    try:
        rows = run_query(
            """
            SELECT it.id, it.inventory_item_id, ii.name AS item_name,
                   it.reason, it.delta_ml, it.notes, it.ts
            FROM inventory_transactions it
            LEFT JOIN inventory_items ii ON it.inventory_item_id = ii.id
            ORDER BY it.ts DESC
            LIMIT %s
            """,
            (int(limit),),
            fetchall=True
        ) or []
        return rows
    except Exception as e:
        log.exception("Failed to load recent inventory transactions")
        return []

def update_inventory_item(item_id, name, current_qty_ml, par_level_ml, cost_cents_per_ml, category):
    """
    Update inventory item metadata. If qty changes, insert an adjustment transaction.
    current_qty_ml itself is updated by DB triggers on inventory_transactions.
    """
    try:
        new_qty = float(current_qty_ml or 0)

        row = run_query(
            """
            WITH old AS (
                SELECT current_qty_ml
                FROM inventory_items
                WHERE id = %s
            ),
            upd AS (
                UPDATE inventory_items
                SET name = %s,
                    par_level_ml = %s,
                    cost_cents_per_ml = %s,
                    category = %s,
                    updated_at = NOW()
                WHERE id = %s
                RETURNING id, (SELECT current_qty_ml FROM old) AS old_qty
            ),
            ins AS (
                INSERT INTO inventory_transactions (inventory_item_id, delta_ml, reason, notes)
                SELECT
                    %s,
                    (%s - old.current_qty_ml) AS delta_ml,
                    'adjustment'::inventory_reason,
                    'Manual edit in Edit Items tab'
                FROM old
                WHERE (%s - old.current_qty_ml) <> 0
                RETURNING id
            )
            SELECT
                (SELECT id FROM upd) AS updated_id,
                (SELECT id FROM ins) AS tx_id;
            """,
            (
                item_id,                 # old
                name, par_level_ml, cost_cents_per_ml, category, item_id,  # upd (NO current_qty_ml here!)
                item_id, new_qty, new_qty,  # ins
            ),
            fetchone=True
        )

        if not row or row.get("updated_id") is None:
            raise Exception("Inventory item not found")

        clear_caches()
        return True

    except Exception as e:
        log.exception("Inventory item update failed")
        st.error(f"Failed to update inventory item: {e}")
        return False


def add_inventory_quantity(item_id, added_qty_ml, note: str = None):
    """
    Add inventory via transaction ledger.
    Inventory quantity is updated by DB triggers.
    """
    try:
        if added_qty_ml is None or added_qty_ml <= 0:
            raise ValueError("Added quantity must be greater than zero")

        # Insert transaction ONLY (trigger updates inventory_items)
        run_query(
            """
            INSERT INTO inventory_transactions (inventory_item_id, delta_ml, reason, notes)
            VALUES (%s, %s, 'purchase'::inventory_reason, %s)
            """,
            (item_id, float(added_qty_ml), note)
        )

        # Read back updated quantity (post-trigger)
        row = run_query(
            """
            SELECT current_qty_ml
            FROM inventory_items
            WHERE id = %s
            """,
            (item_id,),
            fetchone=True
        )

        if not row:
            raise RuntimeError(f"Inventory item {item_id} not found after insert")

        clear_caches()
        return float(row["current_qty_ml"])

    except Exception as e:
        log.exception(
            "Failed to add inventory quantity",
            extra={
                "item_id": item_id,
                "added_qty_ml": added_qty_ml,
                "note": note,
            }
        )
        st.error("❌ Failed to add inventory. Please try again.")
        return None


def add_inventory_item(name, current_qty_ml, par_level_ml, cost_cents_per_ml, category, supplier="Local Supplier"):
    """Add a new inventory item and (optionally) log initial on-hand."""
    try:
        row = run_query("""
            INSERT INTO inventory_items
            (name, base_unit, current_qty_ml, par_level_ml, cost_cents_per_ml, category, supplier)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (name, 'ml', 0, par_level_ml, cost_cents_per_ml, category, supplier),
        fetchone=True)

        item_id = row["id"]

        # If you start it with stock, log it
        if float(current_qty_ml or 0) > 0:
            run_query("""
                INSERT INTO inventory_transactions (inventory_item_id, delta_ml, reason, notes)
                VALUES (%s, %s, 'adjustment'::inventory_reason, %s)
            """, (item_id, float(current_qty_ml), "Initial on-hand set when item was created"))

        clear_caches()
        return True

    except Exception:
        log.exception("Failed to add inventory item")
        st.error("Failed to add inventory item. Please try again.")
        return False


def update_bar_product_price(product_id, new_price_cents):
    """Update bar product price"""
    try:
        run_query("""
            UPDATE bar_products 
            SET price_cents = %s
            WHERE id = %s
        """, (new_price_cents, product_id))
        clear_caches()  # Clear cached data after update
        return True
    except Exception as e:
        log.exception("Failed to update bar product price")
        st.error("Failed to update price. Please try again.")
        return False
    
# =========================
# Inventory Count Mode
# =========================

def list_open_count_sessions(limit: int = 20):
    return run_query(
        """
        SELECT id, started_at, notes, user_id
        FROM inventory_count_sessions
        WHERE status = 'open'
        ORDER BY started_at DESC
        LIMIT %s
        """,
        (int(limit),),
        fetchall=True
    ) or []


def create_count_session(notes: str = None, user_id: str = None) -> int:
    row = run_query(
        """
        INSERT INTO inventory_count_sessions (notes, user_id)
        VALUES (%s, %s)
        RETURNING id
        """,
        (notes, user_id),
        fetchone=True
    )
    return int(row["id"])


def seed_count_items(session_id: int, categories: list[str]):
    # Snapshot current system qty into the count session for selected categories
    run_query(
        """
        INSERT INTO inventory_count_items
          (session_id, inventory_item_id, system_qty_ml, counted_qty_ml, delta_ml, counted_units, unit_ml, notes)
        SELECT
          %s,
          i.id,
          i.current_qty_ml,
          i.current_qty_ml,
          0,
          NULL,
          i.default_unit_ml,
          NULL
        FROM inventory_items i
        WHERE i.category = ANY(%s)
        ON CONFLICT (session_id, inventory_item_id) DO NOTHING
        """,
        (session_id, categories)
    )


def load_count_items(session_id: int):
    return run_query(
        """
        SELECT
          c.inventory_item_id,
          i.name,
          i.category,
          c.system_qty_ml,
          c.counted_units,
          COALESCE(c.unit_ml, i.default_unit_ml) AS unit_ml,
          c.counted_qty_ml,
          c.delta_ml,
          c.notes
        FROM inventory_count_items c
        JOIN inventory_items i ON i.id = c.inventory_item_id
        WHERE c.session_id = %s
        ORDER BY i.category, i.name
        """,
        (session_id,),
        fetchall=True
    ) or []


def save_count_items(session_id: int, df: pd.DataFrame):
    """
    Save edited rows back into inventory_count_items.
    We recompute:
      counted_qty_ml (from counted_units*unit_ml if provided)
      delta_ml = counted_qty_ml - system_qty_ml
    """
    # Normalize columns
    needed_cols = ["inventory_item_id", "system_qty_ml", "counted_units", "unit_ml", "counted_qty_ml", "notes"]
    for col in needed_cols:
        if col not in df.columns:
            df[col] = None

    # Iterate rows (small bar size = fine)
    for _, r in df.iterrows():
        item_id = int(r["inventory_item_id"])
        system_qty = float(r["system_qty_ml"] or 0)

        unit_ml = r["unit_ml"]
        unit_ml = float(unit_ml) if unit_ml not in (None, "") else None

        counted_units = r["counted_units"]
        counted_units = float(counted_units) if counted_units not in (None, "") else None

        counted_qty_ml = r["counted_qty_ml"]
        counted_qty_ml = float(counted_qty_ml) if counted_qty_ml not in (None, "") else None

        # Prefer units-based entry if available
        if counted_units is not None and unit_ml is not None:
            counted_qty_ml = counted_units * unit_ml

        if counted_qty_ml is None:
            counted_qty_ml = system_qty  # default back to system if user left blank

        delta_ml = counted_qty_ml - system_qty

        notes = r.get("notes")
        notes = str(notes).strip() if notes not in (None, "") else None

        run_query(
            """
            UPDATE inventory_count_items
            SET counted_units = %s,
                unit_ml = %s,
                counted_qty_ml = %s,
                delta_ml = %s,
                notes = %s
            WHERE session_id = %s
              AND inventory_item_id = %s
            """,
            (counted_units, unit_ml, counted_qty_ml, delta_ml, notes, int(session_id), item_id)
        )


def finalize_count_session(session_id: int, user_id: str = None):
    """
    Trigger-compatible finalize:
      - recompute deltas
      - insert adjustment transactions (trigger updates inventory_items)
      - mark session completed
    """
    row = run_query(
        """
        WITH recompute AS (
          UPDATE inventory_count_items
          SET delta_ml = counted_qty_ml - system_qty_ml
          WHERE session_id = %s
          RETURNING inventory_item_id, delta_ml, notes
        ),
        changed AS (
          SELECT inventory_item_id, delta_ml, notes
          FROM recompute
          WHERE delta_ml <> 0
        ),
        ins AS (
          INSERT INTO inventory_transactions
            (inventory_item_id, delta_ml, reason, ref_table, ref_id, notes, user_id)
          SELECT
            c.inventory_item_id,
            c.delta_ml,
            'adjustment'::inventory_reason,
            'inventory_count_sessions',
            %s,
            COALESCE(c.notes, 'Inventory count adjustment'),
            %s
          FROM changed c
          RETURNING id
        ),
        sess AS (
          UPDATE inventory_count_sessions
          SET completed_at = NOW(),
              status = 'completed'
          WHERE id = %s
            AND status = 'open'
          RETURNING id
        )
        SELECT
          (SELECT COUNT(*) FROM changed) AS changed_items,
          (SELECT COUNT(*) FROM ins) AS tx_rows,
          (SELECT id FROM sess) AS completed_session_id
        """,
        (int(session_id), int(session_id), user_id, int(session_id)),
        fetchone=True
    )

    if not row or row.get("completed_session_id") is None:
        raise Exception("Session not found or already completed")

    return row


def inventory_count_page():
    st.subheader("🧮 Inventory Count Mode")
    st.caption("Use this for your bi-weekly/monthly counts. Save drafts, then finalize once you're confident.")

    # Session state
    if "count_session_id" not in st.session_state:
        st.session_state.count_session_id = None

    # Top controls: Resume or Start
    open_sessions = list_open_count_sessions(limit=25)

    colA, colB = st.columns([2, 3])

    with colA:
        if open_sessions:
            labels = [
                f"#{s['id']} — {str(s['started_at'])[:19]} — {s.get('notes') or ''}"
                for s in open_sessions
            ]
            sel = st.selectbox("Resume an open count session", options=["(none)"] + labels, index=0)
            if sel != "(none)":
                sid = int(sel.split("—")[0].strip().lstrip("#"))
                st.session_state.count_session_id = sid

    with colB:
        categories = get_inventory_categories()
        selected_cats = st.multiselect("Categories to include", options=categories, default=categories)

        notes = st.text_input("Session notes (optional)", value="")

        if st.button("Start new count session", type="primary"):
            if not selected_cats:
                st.error("Select at least one category.")
            else:
                sid = create_count_session(notes=notes, user_id="streamlit")
                seed_count_items(sid, selected_cats)
                st.session_state.count_session_id = sid
                st.success(f"Started count session #{sid}")
                st.rerun()

    sid = st.session_state.count_session_id
    if not sid:
        st.info("Start a new count session or resume an open one.")
        return

    st.markdown(f"### Active session: **#{sid}**")

    rows = load_count_items(sid)
    if not rows:
        st.warning("This session has no items. (Did you select categories?)")
        return

    df = pd.DataFrame(rows)

    # Friendly computed columns (units)
    def _ml_to_units(ml, unit_ml):
        try:
            if unit_ml and float(unit_ml) > 0:
                return float(ml) / float(unit_ml)
        except Exception:
            pass
        return None

    # If counted_units is blank but unit_ml exists, show an initial suggestion for units based on counted_qty_ml
    df["counted_units"] = df.apply(
        lambda r: r["counted_units"] if r["counted_units"] is not None else _ml_to_units(r["counted_qty_ml"], r["unit_ml"]),
        axis=1
    )

    # Editor view
    st.markdown("#### Enter counts")
    st.caption("Tip: For items with a unit size (like 355ml cans), enter **Counted Units** and it will compute ml automatically.")

    # Only allow editing relevant columns
    edit_df = df[[
        "inventory_item_id",
        "name",
        "category",
        "system_qty_ml",
        "counted_units",
        "unit_ml",
        "counted_qty_ml",
        "delta_ml",
        "notes",
    ]].copy()

    # Make some columns read-only-ish by disabling editing via data_editor config
    edited = st.data_editor(
        edit_df,
        use_container_width=True,
        num_rows="fixed",
        column_config={
            "inventory_item_id": st.column_config.NumberColumn("Item ID", disabled=True),
            "name": st.column_config.TextColumn("Item", disabled=True),
            "category": st.column_config.TextColumn("Category", disabled=True),
            "system_qty_ml": st.column_config.NumberColumn("System (ml)", disabled=True, format="%.0f"),
            "delta_ml": st.column_config.NumberColumn("Delta (ml)", disabled=True, format="%.0f"),
            "counted_units": st.column_config.NumberColumn("Counted Units", format="%.0f"),
            "unit_ml": st.column_config.NumberColumn("Unit ml", format="%.0f"),
            "counted_qty_ml": st.column_config.NumberColumn("Counted (ml)", format="%.0f"),
            "notes": st.column_config.TextColumn("Notes"),
        },
        key=f"count_editor_{sid}"
    )

    # Buttons: Save / Review / Finalize
    col1, col2, col3 = st.columns([1, 1, 1])

    with col1:
        if st.button("💾 Save Draft"):
            try:
                save_count_items(sid, edited)
                st.success("Draft saved.")
                st.rerun()
            except Exception as e:
                log.exception("Failed to save count draft")
                st.error(f"Save failed: {e}")

    # Show review panel (deltas)
    with col2:
        show_only_changes = st.checkbox("Show only changed items", value=True)

    with col3:
        finalize = st.button("✅ Finalize & Apply", type="primary")

    # Reload computed view after save (so deltas reflect server-side calc)
    rows2 = load_count_items(sid)
    df2 = pd.DataFrame(rows2)

    # Summary
    changed_df = df2[df2["delta_ml"] != 0].copy()
    st.markdown("#### Review")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("Items counted", len(df2))
    with c2:
        st.metric("Items changed", len(changed_df))
    with c3:
        st.metric("Total abs delta (ml)", f"{changed_df['delta_ml'].abs().sum():.0f}")

    if show_only_changes:
        st.dataframe(changed_df, use_container_width=True)
    else:
        st.dataframe(df2, use_container_width=True)

    # Finalize handler
    if finalize:
        try:
            # Save latest edits before finalizing
            save_count_items(sid, edited)

            result = finalize_count_session(sid, user_id="streamlit")
            clear_caches()
            st.success(f"Finalized session #{sid}. Adjusted items: {int(result['changed_items'])}. Transactions written: {int(result['tx_rows'])}.")
            st.session_state.count_session_id = None
            st.rerun()
        except Exception as e:
            log.exception("Finalize failed")
            st.error(f"Finalize failed: {e}")

def pricing_management_page():
    """Bar product pricing management page"""
    st.title("💰 Pricing Management")
    st.write("Manage prices for bar products that appear in your POS system.")
    
    # Test database connection
    try:
        connection_test = test_connection()
        if connection_test:
            st.success("✅ Connected to Neon PostgreSQL")
        else:
            st.error("❌ Database connection failed")
            return
    except Exception as e:
        st.error(f"❌ Database connection error: {e}")
        return
    
    # Get bar products
    products = get_bar_products()
    
    if not products:
        st.warning("No bar products found. Create some products first!")
        return
    
    st.subheader("📋 Current Bar Products & Prices")
    
    # Display products in a more user-friendly way
    col1, col2 = st.columns([3, 1])
    
    with col1:
        # Create DataFrame for display
        df_products = pd.DataFrame(products)
        df_products['Price'] = df_products['price_cents'].apply(dollars)
        df_products['Status'] = df_products['is_active'].apply(lambda x: "Active" if x else "Inactive")
        
        # Display table
        display_df = df_products[['name', 'category', 'Price', 'Status', 'description']].copy()
        display_df.columns = ['Product Name', 'Category', 'Price', 'Status', 'Description']
        st.dataframe(display_df, use_container_width=True)
    
    with col2:
        st.subheader("💲 Update Price")
        
        # Product selection
        product_names = [f"{p['name']} (${p['price_cents']/100:.2f})" for p in products]
        selected_idx = st.selectbox("Select product:", range(len(product_names)), 
                                   format_func=lambda x: product_names[x])
        
        if selected_idx is not None:
            selected_product = products[selected_idx]
            current_price = safe_float(selected_product['price_cents']) / 100
            
            st.write(f"**Current Price:** {dollars(selected_product['price_cents'])}")
            
            # Price update form
            with st.form("update_price_form"):
                new_price = st.number_input("New Price ($)", 
                                          min_value=0.01, 
                                          value=current_price,
                                          step=0.25,
                                          format="%.2f")
                
                submitted = st.form_submit_button("Update Price", type="primary")
                
                if submitted:
                    new_price_cents = int(new_price * 100)
                    if update_bar_product_price(selected_product['id'], new_price_cents):
                        st.success(f"✅ Updated {selected_product['name']} price to ${new_price:.2f}")
                        st.rerun()
                    else:
                        st.error("❌ Failed to update price")
    
    st.markdown("---")
    st.subheader("📊 Price Summary")
    
    # Price analytics
    col1, col2, col3, col4 = st.columns(4)
    
    active_products = [p for p in products if p['is_active']]
    if active_products:
        prices = [p['price_cents']/100 for p in active_products]
        
        with col1:
            st.metric("Active Products", len(active_products))
        with col2:
            st.metric("Average Price", f"${sum(prices)/len(prices):.2f}")
        with col3:
            st.metric("Lowest Price", f"${min(prices):.2f}")
        with col4:
            st.metric("Highest Price", f"${max(prices):.2f}")

def members_page():
    """Members management page"""
    st.title("👥 Members Management")
    st.write("View member information and account balances.")
    
    # Test database connection
    try:
        connection_test = test_connection()
        if connection_test:
            st.success("✅ Connected to Neon PostgreSQL")
        else:
            st.error("❌ Database connection failed")
            return
    except Exception as e:
        st.error(f"❌ Database connection error: {e}")
        return
    
    tab1, tab2 = st.tabs(["👥 Members", "💳 Account Balances"])
    
    with tab1:
        st.subheader("Member Directory")
        members = get_members()
        
        if members:
            df_members = pd.DataFrame(members)
            df_members['Full Name'] = df_members['first_name'] + ' ' + df_members['last_name']
            df_members['Status'] = df_members['active'].apply(lambda x: "Active" if x else "Inactive")
            
            display_df = df_members[['Full Name', 'membership_type', 'Status', 'road_name', 'phone', 'email']].copy()
            display_df.columns = ['Name', 'Membership Type', 'Status', 'Road Name', 'Phone', 'Email']
            st.dataframe(display_df, use_container_width=True)
        else:
            st.warning("No members found.")
    
    with tab2:
        st.subheader("Account Balances")
        accounts = get_member_accounts()
        
        if accounts:
            df_accounts = pd.DataFrame(accounts)
            # Convert to cents for proper currency handling
            df_accounts['Balance'] = df_accounts['current_balance'].apply(lambda x: dollars(safe_float(x) * 100))
            df_accounts['Credit Limit'] = df_accounts['credit_limit'].apply(lambda x: dollars(safe_float(x) * 100))
            
            display_df = df_accounts[['display_name', 'Balance', 'Credit Limit', 'account_status']].copy()
            display_df.columns = ['Member', 'Current Balance', 'Credit Limit', 'Status']
            st.dataframe(display_df, use_container_width=True)
        else:
            st.warning("No member accounts found.")

def pos_status_page():
    """POS integration status page"""
    st.title("🎯 POS Integration Status")
    st.write("Monitor your POS system integration and API connectivity.")
    
    # Get API configuration
    api_config = get_api_config()
    
    # API Status Check
    st.subheader("🔗 API Connection Status")
    
    try:
        health_url = f"{api_config['url']}/health"
        
        with st.spinner("Checking API connection..."):
            response = requests.get(health_url, timeout=5)
            response.raise_for_status()
            
            st.success("✅ API is online and responding")
            data = response.json()
            col1, col2 = st.columns(2)
            with col1:
                st.metric("API Status", data.get('status', 'Unknown'))
            with col2:
                st.metric("Database", data.get('database', 'Unknown'))
                
    except requests.HTTPError as e:
        st.error(f"❌ API HTTP error: {e.response.status_code}")
    except requests.RequestException:
        st.error("❌ Failed to connect to API - network or timeout issue")
    except Exception as e:
        log.exception("API health check failed")
        st.error("❌ API connection error")
    
    # Data readiness check
    st.subheader("📊 Data Readiness for POS")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        products = get_bar_products()
        active_products = [p for p in products if p['is_active']]
        st.metric("Active Bar Products", len(active_products))
        if len(active_products) == 0:
            st.warning("⚠️ No active products for POS")
    
    with col2:
        members = get_member_accounts()
        st.metric("Member Accounts", len(members))
        if len(members) == 0:
            st.warning("⚠️ No member accounts found")
    
    with col3:
        inventory = get_inventory_items()
        in_stock = [i for i in inventory if safe_float(i['current_qty_ml']) > 0]
        st.metric("Items in Stock", len(in_stock))
        if len(in_stock) == 0:
            st.warning("⚠️ No items in stock")
    
    # Quick API test
    st.subheader("🧪 Quick API Test")
    if st.button("Test Member Accounts Endpoint"):
        try:
            accounts_url = f"{api_config['url']}/members/accounts"
            
            with st.spinner("Testing member accounts endpoint..."):
                response = requests.get(accounts_url, headers=api_config['headers'], timeout=5)
                response.raise_for_status()
                
                data = response.json()
                st.success(f"✅ Member accounts endpoint working! Found {len(data)} accounts.")
                # Show sample data without exposing sensitive info
                sample_data = data[:3] if len(data) > 3 else data
                if sample_data:
                    # Redact sensitive fields for display
                    for item in sample_data:
                        if 'current_balance' in item:
                            item['current_balance'] = f"${safe_float(item['current_balance']):.2f}"
                    st.json(sample_data)
                
        except requests.HTTPError as e:
            st.error(f"❌ HTTP error: {e.response.status_code}")
        except requests.RequestException:
            st.error("❌ Network or timeout error")
        except Exception as e:
            log.exception("API test failed")
            st.error("❌ API test failed - check configuration")

def inventory_management_page():
    """Main inventory management page"""
    st.title("📦 Inventory Management")
    
    # Test database connection
    try:
        connection_test = test_connection()
        if connection_test and connection_test.get('status') == 'connected':
            st.success("✅ Connected to Neon PostgreSQL")
        else:
            st.error("❌ Database connection issue")
            return
    except Exception as e:
        st.error(f"❌ Database error: {e}")
        return
    
    # Tabs for different functions (added Receive Stock and Transactions tabs)
    tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs(["📋 Current Inventory", "📝 Edit Items",  "📊 Analytics", "⚠️ Low Stock", "➕ Receive Stock", "🧾 Transactions", "🧮 Inventory Count"])
    
    with tab1:
        st.subheader("Current Inventory")
        
        items = get_inventory_items()
        if items:
            # Convert to DataFrame for better display
            df = pd.DataFrame([dict(item) for item in items])
            
            # Format display with safe calculations
            df['current_qty_ml'] = df['current_qty_ml'].apply(safe_float)
            df['par_level_ml'] = df['par_level_ml'].apply(safe_float)
            df['stock_percentage'] = df.apply(lambda row: safe_pct(row['current_qty_ml'], row['par_level_ml']), axis=1)
            
            # Color code by stock level with better contrast
            def color_stock_level(val):
                if val < 25:
                    return 'background-color: #ffebee; color: #c62828; font-weight: bold'  # Light red bg, dark red text
                elif val < 50:
                    return 'background-color: #fff3e0; color: #ef6c00; font-weight: bold'  # Light orange bg, dark orange text
                else:
                    return 'background-color: #e8f5e8; color: #2e7d32; font-weight: bold'  # Light green bg, dark green text
            
            styled_df = df.style.map(color_stock_level, subset=['stock_percentage'])
            st.dataframe(styled_df, width='stretch')
            
            # Summary by category
            st.subheader("📊 Inventory by Category")
            category_summary = df.groupby('category').agg({
                'current_qty_ml': 'sum',
                'par_level_ml': 'sum',
                'id': 'count'
            }).round(0)
            category_summary.columns = ['Current Stock (ml)', 'Par Level (ml)', 'Item Count']
            st.dataframe(category_summary)
        else:
            st.warning("No inventory items found")
    
    with tab2:
        st.subheader("✏️ Edit Inventory Items")
        
        items = get_inventory_items()
        if items:
            # Select item to edit
            item_names = [f"{item['name']} (ID: {item['id']})" for item in items]
            selected_idx = st.selectbox("Select item to edit:", range(len(item_names)), 
                                      format_func=lambda x: item_names[x])
            
            if selected_idx is not None:
                selected_item = items[selected_idx]
                
                with st.form(f"edit_item_{selected_item['id']}"):
                    col1, col2 = st.columns(2)
                    
                    with col1:
                        new_name = st.text_input("Name", value=selected_item['name'])
                        category_options = get_inventory_categories()
                        current_category = selected_item['category']
                        category_idx = category_options.index(current_category) if current_category in category_options else 0
                        new_category = st.selectbox("Category", options=category_options, index=category_idx)
                    
                    with col2:
                        new_current_qty = st.number_input("Current Quantity (ml)", 
                                                        value=safe_float(selected_item['current_qty_ml']), 
                                                        min_value=0.0)
                        new_par_level = st.number_input("Par Level (ml)", 
                                                      value=safe_float(selected_item['par_level_ml']), 
                                                      min_value=0.0)
                        new_cost = st.number_input("Cost (cents per ml)", 
                                                 value=safe_int(selected_item['cost_cents_per_ml']), 
                                                 min_value=0)
                    
                    submitted = st.form_submit_button("💾 Update Item")
                    
                    if submitted:
                        if update_inventory_item(selected_item['id'], new_name, new_current_qty, 
                                               new_par_level, new_cost, new_category):
                            st.success(f"✅ Updated {new_name}")
                            st.rerun()
                        else:
                            st.error("❌ Update failed")
        
        # Add new item section
        st.subheader("➕ Add New Item")
        with st.form("add_new_item"):
            col1, col2 = st.columns(2)
            
            with col1:
                add_name = st.text_input("Item Name")
                add_category = st.selectbox("Category", options=get_inventory_categories())
            
            with col2:
                add_current_qty = st.number_input("Current Quantity (ml)", min_value=0.0, value=0.0)
                add_par_level = st.number_input("Par Level (ml)", min_value=0.0, value=100.0)
                add_cost = st.number_input("Cost (cents per ml)", min_value=0, value=5)
            
            add_supplier = st.text_input("Supplier", value="Local Supplier")
            
            submitted = st.form_submit_button("➕ Add Item")
            
            if submitted and add_name:
                if add_inventory_item(add_name, add_current_qty, add_par_level, add_cost, add_category, add_supplier):
                    st.success(f"✅ Added {add_name}")
                    st.rerun()
    
    with tab3:
        st.subheader("📊 Inventory Analytics")
        
        items = get_inventory_items()
        if items:
            df = pd.DataFrame([dict(item) for item in items])
            df['current_qty_ml'] = df['current_qty_ml'].apply(safe_float)
            df['par_level_ml'] = df['par_level_ml'].apply(safe_float)
            df['stock_percentage'] = df.apply(lambda row: safe_pct(row['current_qty_ml'], row['par_level_ml']), axis=1)
            
            # Stock level distribution
            fig1 = px.bar(df, x='name', y='stock_percentage', color='category',
                         title="Stock Levels by Item (%)",
                         labels={'stock_percentage': 'Stock Level (%)', 'name': 'Item'})
            fig1.add_hline(y=100, line_dash="dash", line_color="green", annotation_text="Par Level")
            fig1.add_hline(y=50, line_dash="dash", line_color="orange", annotation_text="50% Level")
            fig1.add_hline(y=25, line_dash="dash", line_color="red", annotation_text="25% Level")
            st.plotly_chart(fig1, use_container_width=True, theme="streamlit")
            
            # Inventory by category
            category_totals = df.groupby('category')['current_qty_ml'].sum().reset_index()
            fig2 = px.pie(category_totals, values='current_qty_ml', names='category',
                         title="Inventory Distribution by Category (ml)")
            st.plotly_chart(fig2, use_container_width=True, theme="streamlit")
    
    with tab4:
        st.subheader("⚠️ Low Stock Alert")
        
        low_stock = get_low_stock_items()
        if low_stock:
            st.warning(f"🚨 {len(low_stock)} items are below par level!")
            
            df_low = pd.DataFrame([dict(item) for item in low_stock])
            df_low['current_qty_ml'] = df_low['current_qty_ml'].apply(safe_float)
            df_low['par_level_ml'] = df_low['par_level_ml'].apply(safe_float)
            df_low['stock_percentage'] = df_low['stock_percentage'].apply(lambda x: round(safe_float(x), 1))
            df_low['shortage_ml'] = df_low['par_level_ml'] - df_low['current_qty_ml']
            
            # Color code by urgency with consistent readable colors
            def color_urgency(val):
                if val < 10:
                    return 'background-color: #ffebee; color: #c62828; font-weight: bold'  # Light red bg, dark red text
                elif val < 25:
                    return 'background-color: #fff3e0; color: #ef6c00; font-weight: bold'  # Light orange bg, dark orange text
                else:
                    return 'background-color: #f3e5f5; color: #7b1fa2; font-weight: bold'  # Light purple bg, dark purple text
            
            styled_low = df_low.style.map(color_urgency, subset=['stock_percentage'])
            st.dataframe(styled_low, width='stretch')
        else:
            st.success("✅ All items are at or above par level!")

    with tab5:
        st.subheader("➕ Receive Stock / Add Purchased Quantity")

        items = get_inventory_items()
        if not items:
            st.warning("No inventory items found to receive stock for.")
        else:
            item_options = [f"{i['name']} (ID: {i['id']}) - {safe_float(i['current_qty_ml']):.0f} ml on hand" for i in items]
            selected_idx = st.selectbox("Select item to receive:", range(len(item_options)), format_func=lambda x: item_options[x])

            if selected_idx is not None:
                selected_item = items[selected_idx]
                with st.form(f"receive_stock_{selected_item['id']}"):
                    col1, col2 = st.columns(2)
                    with col1:
                        # Allow user to enter either total ml, number of bottles, or cases/packs
                        # Per-item key so widget state doesn't collide when switching selected items
                        # Use radio for clearer UX but render all input controls in expanders so DOM is stable
                        input_mode = st.radio("Input mode", options=["ml", "bottles", "cases"], index=0, key=f"input_mode_{selected_item['id']}")

                        # --- By total ml (stable DOM inside expander) ---
                        with st.expander("By total ml", expanded=(input_mode == 'ml')):
                            ml_input = st.number_input("Quantity to add (ml)", min_value=0.0, value=100.0, step=1.0, key=f"ml_input_{selected_item['id']}")

                        # --- By bottles ---
                        bottle_sizes = {
                            '50 ml (mini)': 50,
                            '200 ml': 200,
                            '375 ml (half-bottle)': 375,
                            '500 ml': 500,
                            '700 ml / 750 ml (standard)': 750,
                            '1 L (1000 ml)': 1000,
                            '1.75 L (1750 ml)': 1750
                        }
                        with st.expander("By bottles", expanded=(input_mode == 'bottles')):
                            bottle_size_label = st.selectbox("Bottle size", options=list(bottle_sizes.keys()), index=4, key=f"bottle_size_{selected_item['id']}")
                            # Use integer step for bottle counts (people rarely buy fractional bottles)
                            bottle_count = st.number_input("Number of bottles", min_value=0, value=1, step=1, key=f"bottle_count_{selected_item['id']}")

                        # --- By cases / packs ---
                        pack_sizes = {
                            '12-pack': 12,
                            '24-pack': 24,
                            '35-pack': 35,
                            'Other (enter count)': 'other'
                        }
                        with st.expander("By cases / packs", expanded=(input_mode == 'cases')):
                            # clearer label and per-item key to avoid widget collisions
                            pack_label = st.selectbox("Case size", options=list(pack_sizes.keys()), index=1, key=f"case_size_{selected_item['id']}")
                            if pack_sizes[pack_label] == 'other':
                                pack_count = st.number_input("Units per case", min_value=1, value=24, step=1, key=f"units_per_case_{selected_item['id']}")
                            else:
                                pack_count = pack_sizes[pack_label]

                            pack_quantity = st.number_input("Number of cases", min_value=0, value=1, step=1, key=f"num_cases_{selected_item['id']}")

                            # Choose unit volume (ml) for each bottle/can in the pack
                            common_unit_volumes = {
                                '355 ml (standard can)': 355,
                                '330 ml': 330,
                                '375 ml (half-bottle)': 375,
                                '440 ml / 473 ml (tall can)': 473,
                                '500 ml': 500,
                                'Custom (ml)': 'custom'
                            }
                            unit_vol_label = st.selectbox("Unit volume", options=list(common_unit_volumes.keys()), index=0, key=f"unit_vol_{selected_item['id']}")
                            if common_unit_volumes[unit_vol_label] == 'custom':
                                unit_ml = st.number_input("Unit volume (ml)", min_value=1.0, value=355.0, step=1.0, key=f"unit_ml_{selected_item['id']}")
                            else:
                                unit_ml = common_unit_volumes[unit_vol_label]

                        # Compute add_qty_ml from the chosen mode using the stable widget values
                        if input_mode == 'ml':
                            add_qty_ml = float(ml_input)
                        elif input_mode == 'bottles':
                            add_qty_ml = float(bottle_count) * bottle_sizes.get(bottle_size_label, 0)
                        else:
                            add_qty_ml = float(pack_quantity) * float(pack_count) * float(unit_ml)

                        # Always show a computed preview so user can confirm what will be added
                        try:
                            computed_ml = float(add_qty_ml)
                        except Exception:
                            computed_ml = 0.0
                        st.markdown(f"**Total to be added:** {computed_ml:.0f} ml")

                        add_cost = st.number_input("Cost (cents per ml) - optional", min_value=0, value=safe_int(selected_item.get('cost_cents_per_ml') or 0))
                    with col2:
                        supplier = st.text_input("Supplier", value=selected_item.get('supplier') or "")
                        notes = st.text_area("Notes (optional)")

                    submitted = st.form_submit_button("➕ Add Stock")

                    if submitted:
                        if add_qty_ml <= 0:
                            st.error("Please enter a quantity greater than zero")
                        else:
                            note_text = notes if notes else (f"Received from {supplier}" if supplier else notes)
                            new_qty = add_inventory_quantity(selected_item['id'], add_qty_ml, note=note_text)
                            if new_qty is not None:
                                # Optionally update cost if provided
                                try:
                                    provided_cost = int(add_cost) if add_cost and add_cost > 0 else None
                                except Exception:
                                    provided_cost = None

                                if provided_cost and provided_cost != safe_int(selected_item.get('cost_cents_per_ml') or 0):
                                    try:
                                        run_query("UPDATE inventory_items SET cost_cents_per_ml = %s WHERE id = %s", (provided_cost, selected_item['id']))
                                        clear_caches()
                                    except Exception:
                                        log.exception("Failed to update cost after receiving stock")

                                # Show friendly summary depending on input mode
                                if input_mode == 'ml':
                                    added_display = f"{add_qty_ml:.0f} ml"

                                elif input_mode == 'bottles':
                                    added_display = f"{bottle_count} x {bottle_size_label} = {add_qty_ml:.0f} ml"

                                else:  # cases
                                    # pack_quantity = number of cases, pack_count = units per case, unit_ml = ml per unit
                                    try:
                                        unit_ml_display = float(unit_ml)
                                    except Exception:
                                        unit_ml_display = 0.0
                                    added_display = (
                                        f"{int(pack_quantity)} cases × {int(pack_count)} units/case × {unit_ml_display:.0f} ml = {add_qty_ml:.0f} ml"
                                    )

                                st.success(f"✅ Added {added_display} to {selected_item['name']}. New on-hand: {new_qty:.0f} ml")
                                st.rerun()

    with tab6:
        st.subheader("🧾 Recent Inventory Transactions")

        # Controls for transactions view
        col1, col2 = st.columns([1, 2])
        with col1:
            limit = st.number_input("Limit", min_value=10, max_value=1000, value=50, step=10)
        with col2:
            items = get_inventory_items()
            item_options = ["All Items"] + [f"{i['name']} (ID:{i['id']})" for i in items]
            selected_item_filter = st.selectbox("Filter by item", options=item_options, index=0)

        transactions = get_recent_inventory_transactions(limit=int(limit))

        # Apply filtering if a specific item is selected
        if selected_item_filter and selected_item_filter != "All Items":
            try:
                # Extract ID from label
                sid = int(selected_item_filter.split('ID:')[-1].strip(') '))
                transactions = [t for t in transactions if t.get('inventory_item_id') == sid]
            except Exception:
                pass

        if not transactions:
            st.info("No recent transactions found.")
        else:
            # Build dataframe for display
            df_tx = pd.DataFrame([{
                'Date': t['ts'].strftime('%Y-%m-%d %H:%M:%S') if getattr(t['ts'], 'strftime', None) else str(t['ts']),
                'Item': t.get('item_name') or f"ID:{t.get('inventory_item_id')}",
                'Type': t.get('reason'),
                'Quantity (ml)': float(t.get('delta_ml') or 0),
                'Notes': t.get('notes') or ''
            } for t in transactions])

            st.dataframe(df_tx, use_container_width=True)

            # CSV download
            csv = df_tx.to_csv(index=False)
            st.download_button("Download CSV", data=csv, file_name="inventory_transactions.csv", mime='text/csv')
    
    with tab7:
        inventory_count_page()


def bar_products_page():
    """Bar products management page"""
    st.title("🍹 Bar Products Management")
    st.write("Manage your sellable bar products, prices, and categories.")
    
    # Create tabs
    tab1, tab2, tab3 = st.tabs(["📋 View Products", "✏️ Edit Product", "➕ Add Product"])
    
    with tab1:
        st.subheader("Current Bar Products")
        products = get_bar_products()
        
        if products:
            # Group by category
            categories = {}
            for product in products:
                cat = product['category']
                if cat not in categories:
                    categories[cat] = []
                categories[cat].append(product)
            
            for category in sorted(categories.keys()):
                st.write(f"**{category.upper()}**")
                df_data = []
                for product in categories[category]:
                    status = "✅ Active" if product['is_active'] else "❌ Inactive"
                    df_data.append({
                        'ID': product['id'],
                        'Name': product['name'],
                        'Price': dollars(product['price_cents']),
                        'Status': status,
                        'Description': product.get('description', '')
                    })
                
                if df_data:
                    df = pd.DataFrame(df_data)
                    st.dataframe(df, width='stretch', hide_index=True)
                st.write("")
        else:
            st.warning("No bar products found.")
    
    with tab2:
        st.subheader("Edit Bar Product")
        products = get_bar_products()
        
        if products:
            product_options = [f"{p['name']} - ${p['price_cents']/100:.2f}" for p in products]
            selected_idx = st.selectbox("Select product to edit:", range(len(product_options)), 
                                      format_func=lambda x: product_options[x])
            
            if selected_idx is not None:
                product = products[selected_idx]
                
                with st.form("edit_product_form"):
                    st.write(f"**Editing: {product['name']}**")
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        new_name = st.text_input("Product Name", value=product['name'])
                        new_price = st.number_input("Price ($)", value=safe_float(product['price_cents'])/100, 
                                                  min_value=0.01, step=0.25, format="%.2f")
                        category_options = get_product_categories()
                        current_idx = category_options.index(product['category']) if product['category'] in category_options else 0
                        new_category = st.selectbox("Category", category_options, index=current_idx)
                    
                    with col2:
                        new_description = st.text_area("Description", value=product.get('description', ''))
                        new_active = st.checkbox("Active", value=product['is_active'])
                    
                    col1, col2, col3 = st.columns([1, 1, 1])
                    with col1:
                        if st.form_submit_button("💾 Update Product", type="primary"):
                            try:
                                run_query("""
                                    UPDATE bar_products 
                                    SET name = %s, price_cents = %s, category = %s, 
                                        description = %s, is_active = %s
                                    WHERE id = %s
                                """, (new_name, int(new_price * 100), new_category, 
                                     new_description, new_active, product['id']))
                                clear_caches()
                                st.success("✅ Product updated successfully!")
                                st.rerun()
                            except Exception as e:
                                log.exception("Failed to update bar product")
                                st.error("❌ Failed to update product. Please try again.")
                    
                    with col3:
                        if st.form_submit_button("🗑️ Delete Product", type="secondary"):
                            try:
                                # First delete any recipes that use this product
                                run_query("DELETE FROM recipes WHERE bar_product_id = %s", (product['id'],))
                                # Then delete the product
                                run_query("DELETE FROM bar_products WHERE id = %s", (product['id'],))
                                clear_caches()
                                st.success("✅ Product deleted successfully!")
                                st.rerun()
                            except Exception as e:
                                log.exception("Failed to delete bar product")
                                st.error(f"❌ Failed to delete product: {e}")
        else:
            st.warning("No products available to edit.")
    
    with tab3:
        st.subheader("Add New Bar Product")
        
        with st.form("add_product_form"):
            col1, col2 = st.columns(2)
            
            with col1:
                add_name = st.text_input("Product Name")
                add_price = st.number_input("Price ($)", min_value=0.01, step=0.25, format="%.2f")
                add_category = st.selectbox("Category", get_product_categories())
            
            with col2:
                add_description = st.text_area("Description")
                add_active = st.checkbox("Active", value=True)
            
            if st.form_submit_button("➕ Add Product", type="primary"):
                if add_name and add_price > 0:
                    try:
                        run_query("""
                            INSERT INTO bar_products (name, price_cents, category, description, is_active)
                            VALUES (%s, %s, %s, %s, %s)
                        """, (add_name, int(add_price * 100), add_category, add_description, add_active))
                        clear_caches()
                        st.success("✅ Product added successfully!")
                        st.rerun()
                    except Exception as e:
                        log.exception("Failed to add bar product")
                        st.error(f"❌ Failed to add product: {e}")
                else:
                    st.error("❌ Please provide a product name and valid price.")

def recipes_page():
    """Recipe management page"""
    st.title("📋 Recipe Management")
    st.write("Manage recipes that define how bar products use inventory items.")
    
    # Create tabs
    tab1, tab2, tab3 = st.tabs(["📋 View Recipes", "✏️ Edit Recipe", "➕ Add Recipe"])
    
    with tab1:
        st.subheader("Current Recipes")
        
        recipes = run_query("""
            SELECT bp.name as product_name, ii.name as ingredient_name, 
                   r.qty_ml, bp.category, bp.id as product_id, ii.id as ingredient_id,
                   r.bar_product_id, r.inventory_item_id
            FROM recipes r
            JOIN bar_products bp ON r.bar_product_id = bp.id
            JOIN inventory_items ii ON r.inventory_item_id = ii.id
            ORDER BY bp.name, r.qty_ml DESC
        """, fetchall=True)
        
        if recipes:
            # Group by product
            products = {}
            for recipe in recipes:
                prod_name = recipe['product_name']
                if prod_name not in products:
                    products[prod_name] = []
                products[prod_name].append(recipe)
            
            for product_name in sorted(products.keys()):
                st.write(f"**🍹 {product_name}**")
                recipe_data = []
                total_ml = 0
                for recipe in products[product_name]:
                    recipe_data.append({
                        'Ingredient': recipe['ingredient_name'],
                        'Amount (ml)': recipe['qty_ml'],
                        'Product ID': recipe['product_id'],
                        'Ingredient ID': recipe['ingredient_id']
                    })
                    total_ml += recipe['qty_ml']
                
                if recipe_data:
                    df = pd.DataFrame(recipe_data)
                    st.dataframe(df, width='stretch', hide_index=True)
                    st.caption(f"Total volume: {total_ml}ml")
                st.write("")
        else:
            st.warning("No recipes found.")
    
    with tab2:
        st.subheader("Edit Complete Recipe")
        st.write("Select a bar product to view and edit its complete recipe with all ingredients.")
        
        products = get_bar_products()
        inventory_items = get_inventory_items()
        
        if products and inventory_items:
            # Step 1: Select the bar product to edit
            st.write("**Step 1: Select Bar Product to Edit**")
            product_options = [f"{p['name']} ({p['category']}) - ${p['price_cents']/100:.2f}" for p in products]
            selected_product_idx = st.selectbox("Choose the bar product to edit:", 
                                              range(len(product_options)), 
                                              format_func=lambda x: product_options[x],
                                              key="edit_product_select")
            
            if selected_product_idx is not None:
                selected_product = products[selected_product_idx]
                st.info(f"🍹 Editing recipe for: **{selected_product['name']}**")
                
                # Step 2: Edit Bar Product Details
                st.write("**Step 2: Edit Bar Product Details**")
                with st.expander("📝 Edit Product Name, Price & Category", expanded=False):
                    with st.form("edit_product_details_form"):
                        col1, col2, col3 = st.columns(3)
                        
                        with col1:
                            new_name = st.text_input("Product Name", value=selected_product['name'])
                        with col2:
                            new_price = st.number_input("Price ($)", 
                                                      value=selected_product['price_cents']/100, 
                                                      min_value=0.01, step=0.25, format="%.2f")
                        with col3:
                            current_category = selected_product.get('category', 'Mixed Drinks')
                            category_options = get_product_categories()
                            if current_category in category_options:
                                default_idx = category_options.index(current_category)
                            else:
                                default_idx = category_options.index('Mixed Drinks') if 'Mixed Drinks' in category_options else 0
                            new_category = st.selectbox("Category", category_options, index=default_idx)
                        
                        new_description = st.text_area("Description", 
                                                     value=selected_product.get('description', '') or '')
                        new_active = st.checkbox("Active", value=selected_product.get('is_active', True))
                        
                        if st.form_submit_button("💾 Update Product Details", type="secondary"):
                            try:
                                run_query("""
                                    UPDATE bar_products 
                                    SET name = %s, price_cents = %s, category = %s, 
                                        description = %s, is_active = %s
                                    WHERE id = %s
                                """, (new_name, int(new_price * 100), new_category, 
                                     new_description, new_active, selected_product['id']))
                                st.success(f"✅ Updated product details for {new_name}!")
                                st.rerun()
                            except Exception as e:
                                st.error(f"❌ Failed to update product: {e}")
                
                st.write("---")
                
                # Step 3: Show current recipe
                st.write("**Step 3: Current Recipe Ingredients**")
                existing_recipes = run_query("""
                    SELECT ii.name as ingredient_name, r.qty_ml, ii.id as ingredient_id
                    FROM recipes r
                    JOIN inventory_items ii ON r.inventory_item_id = ii.id
                    WHERE r.bar_product_id = %s
                    ORDER BY r.qty_ml DESC
                """, (selected_product['id'],), fetchall=True)
                
                if existing_recipes:
                    total_volume = 0
                    for recipe in existing_recipes:
                        col1, col2 = st.columns([3, 1])
                        with col1:
                            st.write(f"• {recipe['qty_ml']}ml {recipe['ingredient_name']}")
                        with col2:
                            if st.button(f"🗑️", key=f"edit_remove_{recipe['ingredient_id']}", 
                                        help=f"Remove {recipe['ingredient_name']}"):
                                try:
                                    run_query("""
                                        DELETE FROM recipes 
                                        WHERE bar_product_id = %s AND inventory_item_id = %s
                                    """, (selected_product['id'], recipe['ingredient_id']))
                                    st.success(f"✅ Removed {recipe['ingredient_name']} from recipe!")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"❌ Failed to remove ingredient: {e}")
                        total_volume += recipe['qty_ml']
                    st.caption(f"Total volume: {total_volume}ml")
                else:
                    st.write("*No ingredients in this recipe yet*")
                
                st.write("---")
                
                # Step 4: Add or modify ingredients
                st.write("**Step 4: Add or Modify Ingredients**")
                
                col1, col2 = st.columns(2)
                
                with col1:
                    st.write("**Add/Update Ingredient:**")
                    inventory_options = [f"{i['name']} ({i['category']})" for i in inventory_items]
                    selected_inventory_idx = st.selectbox("Select ingredient:", 
                                                        range(len(inventory_options)), 
                                                        format_func=lambda x: inventory_options[x],
                                                        key="edit_ingredient_select")
                
                with col2:
                    st.write("**Quantity:**")
                    
                    # Initialize default quantity in session state if not exists
                    if "edit_selected_qty" not in st.session_state:
                        st.session_state.edit_selected_qty = 44.0
                    
                    # Quick quantity buttons (before the number input)
                    st.write("Quick amounts:")
                    col_a, col_b, col_c, col_d = st.columns(4)
                    with col_a:
                        if st.button("30ml", key="edit_q30"):
                            st.session_state.edit_selected_qty = 30.0
                    with col_b:
                        if st.button("44ml", key="edit_q44"):
                            st.session_state.edit_selected_qty = 44.0
                    with col_c:
                        if st.button("150ml", key="edit_q150"):
                            st.session_state.edit_selected_qty = 150.0
                    with col_d:
                        if st.button("355ml", key="edit_q355"):
                            st.session_state.edit_selected_qty = 355.0
                    
                    # Number input using the session state value
                    qty_ml = st.number_input("Amount (ml)", min_value=0.1, step=1.0, 
                                           value=st.session_state.edit_selected_qty, format="%.1f", key="edit_qty_input")
                
                # Add/Update ingredient button
                if st.button("🔄 Add/Update This Ingredient", type="primary", key="edit_add_ingredient"):
                    if selected_inventory_idx is not None and qty_ml > 0:
                        try:
                            inventory_id = inventory_items[selected_inventory_idx]['id']
                            ingredient_name = inventory_items[selected_inventory_idx]['name']
                            
                            # Check if this ingredient is already in the recipe
                            existing = run_query("""
                                SELECT qty_ml FROM recipes 
                                WHERE bar_product_id = %s AND inventory_item_id = %s
                            """, (selected_product['id'], inventory_id), fetchone=True)
                            
                            if existing:
                                # Update existing ingredient
                                run_query("""
                                    UPDATE recipes SET qty_ml = %s 
                                    WHERE bar_product_id = %s AND inventory_item_id = %s
                                """, (qty_ml, selected_product['id'], inventory_id))
                                st.success(f"✅ Updated {ingredient_name} to {qty_ml}ml in recipe!")
                            else:
                                # Add new ingredient
                                run_query("""
                                    INSERT INTO recipes (bar_product_id, inventory_item_id, qty_ml)
                                    VALUES (%s, %s, %s)
                                """, (selected_product['id'], inventory_id, qty_ml))
                                st.success(f"✅ Added {qty_ml}ml {ingredient_name} to recipe!")
                            
                            st.rerun()
                        except Exception as e:
                            st.error(f"❌ Failed to add/update ingredient: {e}")
                    else:
                        st.error("❌ Please select an ingredient and valid quantity.")
        else:
            st.warning("Need both bar products and inventory items to edit recipes.")
    
    with tab3:
        st.subheader("Build Complete Recipe")
        st.write("Create a recipe by adding multiple ingredients to a bar product.")
        
        products = get_bar_products()
        inventory_items = get_inventory_items()
        
        if products and inventory_items:
            # Step 1: Select the bar product
            st.write("**Step 1: Select Bar Product**")
            product_options = [f"{p['name']} ({p['category']}) - ${p['price_cents']/100:.2f}" for p in products]
            selected_product_idx = st.selectbox("Choose the bar product to create a recipe for:", 
                                              range(len(product_options)), 
                                              format_func=lambda x: product_options[x])
            
            if selected_product_idx is not None:
                selected_product = products[selected_product_idx]
                st.info(f"🍹 Building recipe for: **{selected_product['name']}**")
                
                # Show existing ingredients for this product
                existing_recipes = run_query("""
                    SELECT ii.name as ingredient_name, r.qty_ml, ii.id as ingredient_id
                    FROM recipes r
                    JOIN inventory_items ii ON r.inventory_item_id = ii.id
                    WHERE r.bar_product_id = %s
                    ORDER BY r.qty_ml DESC
                """, (selected_product['id'],), fetchall=True)
                
                if existing_recipes:
                    st.write("**Current Recipe:**")
                    total_volume = 0
                    for recipe in existing_recipes:
                        st.write(f"• {recipe['qty_ml']}ml {recipe['ingredient_name']}")
                        total_volume += recipe['qty_ml']
                    st.caption(f"Total volume: {total_volume}ml")
                else:
                    st.write("*No ingredients added yet*")
                
                st.write("---")
                
                # Step 2: Add ingredients
                st.write("**Step 2: Add Ingredients**")
                
                # Quick add common ingredients
                col1, col2 = st.columns(2)
                
                with col1:
                    st.write("**Add Ingredient:**")
                    inventory_options = [f"{i['name']} ({i['category']})" for i in inventory_items]
                    selected_inventory_idx = st.selectbox("Select ingredient:", 
                                                        range(len(inventory_options)), 
                                                        format_func=lambda x: inventory_options[x],
                                                        key="ingredient_select")
                
                with col2:
                    st.write("**Quantity:**")
                    
                    # Initialize default quantity in session state if not exists
                    if "add_selected_qty" not in st.session_state:
                        st.session_state.add_selected_qty = 44.0
                    
                    # Quick quantity buttons (before the number input)
                    st.write("Quick amounts:")
                    col_a, col_b, col_c, col_d = st.columns(4)
                    with col_a:
                        if st.button("30ml", key="q30"):
                            st.session_state.add_selected_qty = 30.0
                    with col_b:
                        if st.button("44ml", key="q44"):
                            st.session_state.add_selected_qty = 44.0
                    with col_c:
                        if st.button("150ml", key="q150"):
                            st.session_state.add_selected_qty = 150.0
                    with col_d:
                        if st.button("355ml", key="q355"):
                            st.session_state.add_selected_qty = 355.0
                    
                    # Number input using the session state value
                    qty_ml = st.number_input("Amount (ml)", min_value=0.1, step=1.0, 
                                           value=st.session_state.add_selected_qty, format="%.1f", key="qty_input")
                
                # Add ingredient button
                if st.button("➕ Add This Ingredient", type="primary"):
                    if selected_inventory_idx is not None and qty_ml > 0:
                        try:
                            inventory_id = inventory_items[selected_inventory_idx]['id']
                            ingredient_name = inventory_items[selected_inventory_idx]['name']
                            
                            # Check if this ingredient is already in the recipe
                            existing = run_query("""
                                SELECT qty_ml FROM recipes 
                                WHERE bar_product_id = %s AND inventory_item_id = %s
                            """, (selected_product['id'], inventory_id), fetchone=True)
                            
                            if existing:
                                # Update existing ingredient
                                run_query("""
                                    UPDATE recipes SET qty_ml = %s 
                                    WHERE bar_product_id = %s AND inventory_item_id = %s
                                """, (qty_ml, selected_product['id'], inventory_id))
                                st.success(f"✅ Updated {ingredient_name} to {qty_ml}ml in recipe!")
                            else:
                                # Add new ingredient
                                run_query("""
                                    INSERT INTO recipes (bar_product_id, inventory_item_id, qty_ml)
                                    VALUES (%s, %s, %s)
                                """, (selected_product['id'], inventory_id, qty_ml))
                                st.success(f"✅ Added {qty_ml}ml {ingredient_name} to recipe!")
                            
                            st.rerun()
                        except Exception as e:
                            st.error(f"❌ Failed to add ingredient: {e}")
                    else:
                        st.error("❌ Please select an ingredient and valid quantity.")
                
                # Remove ingredients section
                if existing_recipes:
                    st.write("---")
                    st.write("**Step 3: Remove Ingredients (if needed)**")
                    
                    for recipe in existing_recipes:
                        col1, col2 = st.columns([3, 1])
                        with col1:
                            st.write(f"• {recipe['qty_ml']}ml {recipe['ingredient_name']}")
                        with col2:
                            if st.button(f"🗑️", key=f"remove_{recipe['ingredient_id']}", 
                                        help=f"Remove {recipe['ingredient_name']}"):
                                try:
                                    run_query("""
                                        DELETE FROM recipes 
                                        WHERE bar_product_id = %s AND inventory_item_id = %s
                                    """, (selected_product['id'], recipe['ingredient_id']))
                                    st.success(f"✅ Removed {recipe['ingredient_name']} from recipe!")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"❌ Failed to remove ingredient: {e}")
        else:
            st.warning("Need both bar products and inventory items to create recipes.")

def main():
    """Main application"""
    st.set_page_config(
        page_title="Inventory Management",
        page_icon="🍻",
        layout="wide"
    )
    
    # Initialize session state
    if 'authenticated' not in st.session_state:
        st.session_state.authenticated = False
    
    # Show login or main app
    if not st.session_state.authenticated:
        login_form()
    else:
        # Get selected page from sidebar
        selected_page = sidebar()
        
        # Route to appropriate page
        if selected_page == "📦 Inventory":
            inventory_management_page()
        elif selected_page == "💰 Pricing":
            pricing_management_page()
        elif selected_page == "🍹 Bar Products":
            bar_products_page()
        elif selected_page == "📋 Recipes":
            recipes_page()
        elif selected_page == "👥 Members":
            members_page()
        elif selected_page == "🎯 POS Status":
            pos_status_page()
        else:
            inventory_management_page()  # Default page

if __name__ == "__main__":
    main()