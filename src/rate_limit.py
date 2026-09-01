"""
Centralized rate limiting configuration for the API.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address


READ_LIMIT = "120/minute"
WRITE_LIMIT = "30/minute"
TRANSACTION_LIMIT = "20/minute"
DELETE_LIMIT = "10/minute"


limiter = Limiter(
    key_func=get_remote_address,
)