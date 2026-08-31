# src/utils.py
"""
Utility functions for the Inventory application
Contains helpers for data formatting, calculations, and common operations
"""
import streamlit as st
from typing import Union, Optional

def safe_pct(current: Union[int, float, None], par: Union[int, float, None]) -> float:
    """
    Safely calculate percentage with division by zero protection
    
    Args:
        current: Current value (numerator)
        par: Par/target value (denominator)
    
    Returns:
        Percentage as float, 0.0 if invalid inputs
    """
    try:
        cur = float(current or 0)
        par = float(par or 0)
        return round((cur / par * 100), 1) if par > 0 else 0.0
    except (ValueError, TypeError):
        return 0.0

def dollars(cents: Union[int, float, None]) -> str:
    """
    Convert cents to dollar string format
    Handles None and invalid values gracefully
    
    Args:
        cents: Amount in cents
    
    Returns:
        Formatted dollar string (e.g., "$12.34")
    """
    try:
        return f"${(int(cents or 0))/100:.2f}"
    except (ValueError, TypeError):
        return "$0.00"

def safe_float(value: Union[int, float, str, None], default: float = 0.0) -> float:
    """
    Safely convert value to float with default fallback
    
    Args:
        value: Value to convert
        default: Default value if conversion fails
    
    Returns:
        Float value or default
    """
    try:
        return float(value or default)
    except (ValueError, TypeError):
        return default

def safe_int(value: Union[int, float, str, None], default: int = 0) -> int:
    """
    Safely convert value to int with default fallback
    
    Args:
        value: Value to convert
        default: Default value if conversion fails
    
    Returns:
        Integer value or default
    """
    try:
        return int(value or default)
    except (ValueError, TypeError):
        return default

def format_volume(ml: Union[int, float, None]) -> str:
    """
    Format volume in ml with appropriate units
    
    Args:
        ml: Volume in milliliters
    
    Returns:
        Formatted volume string
    """
    try:
        volume = float(ml or 0)
        if volume >= 1000:
            return f"{volume/1000:.1f}L"
        else:
            return f"{volume:.0f}ml"
    except (ValueError, TypeError):
        return "0ml"

def get_status_color(percentage: float) -> str:
    """
    Get color coding for stock percentage levels
    
    Args:
        percentage: Stock percentage (0-100+)
    
    Returns:
        CSS color class or inline style
    """
    if percentage < 25:
        return "🔴"  # Critical
    elif percentage < 50:
        return "🟡"  # Warning
    elif percentage < 100:
        return "🟢"  # Good
    else:
        return "✅"  # Overstocked

def clear_caches():
    """
    Clear Streamlit caches when data changes
    Call this after database updates
    """
    if hasattr(st, 'cache_data'):
        st.cache_data.clear()
    # Also clear legacy cache if present
    if hasattr(st, 'legacy_caching') and hasattr(st.legacy_caching, 'clear_cache'):
        st.legacy_caching.clear_cache()

def logout_widget():
    """
    Display logout button in sidebar
    Clears authentication session state
    """
    with st.sidebar:
        st.markdown("---")
        if st.button("🔒 Logout", help="Sign out of the inventory system"):
            # Clear authentication state
            for key in ("authenticated", "login_time"):
                st.session_state.pop(key, None)
            st.rerun()

def session_expired(login_time, max_hours: int = 8) -> bool:
    """
    Check if user session has expired
    
    Args:
        login_time: When user logged in
        max_hours: Maximum session duration in hours
    
    Returns:
        True if session expired
    """
    if not login_time:
        return True
    
    from datetime import datetime, timedelta
    return datetime.now() - login_time > timedelta(hours=max_hours)