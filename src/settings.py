# src/settings.py
"""
Centralized secrets and configuration management
Handles environment variables with secure fallbacks
"""
import os
from functools import lru_cache
import logging

log = logging.getLogger(__name__)

@lru_cache
def get_settings():
    """
    Get application settings from environment variables.

    Settings are cached because configuration does not
    normally change during application runtime.
    """
    settings = {
        "APP_PASSWORD": os.getenv("APP_PASSWORD", ""),
        "API_URL": os.getenv("API_URL", "http://localhost:8000"),
        "API_KEY": os.getenv("API_KEY", ""),
    }

    # Log configuration status without exposing secret values.
    log.info(
        "Settings loaded - APP_PASSWORD: %s, API_KEY: %s",
        "set" if settings["APP_PASSWORD"] else "not set",
        "set" if settings["API_KEY"] else "not set",
    )

    return settings


def get_app_password():
    """
    Return the application password from the environment.
    """
    password = get_settings()["APP_PASSWORD"]

    if not password:
        raise RuntimeError(
            "APP_PASSWORD environment variable is not set."
        )

    return password


def get_api_config():
    """
    Return the API URL and authentication headers.
    """
    settings = get_settings()

    api_url = settings["API_URL"].rstrip("/")

    headers = {}

    if settings["API_KEY"]:
        headers["Authorization"] = (
            f"Bearer {settings['API_KEY']}"
        )
    else:
        log.warning(
            "API_KEY is not set - authenticated API calls may fail."
        )

    return {
        "url": api_url,
        "headers": headers,
    }

# Application constants - centralized to avoid inconsistencies
INVENTORY_CATEGORIES = ["beer", "spirits", "soda", "NA", "cards", "garnish"]
PRODUCT_CATEGORIES = ["Shots", "Beer", "Soda", "Mixed Drinks", "Cards", "NA"]

def get_inventory_categories():
    """Get standardized inventory category options"""
    return INVENTORY_CATEGORIES.copy()

def get_product_categories():
    """Get standardized product category options"""
    return PRODUCT_CATEGORIES.copy()