# src/api.py
"""
REST API endpoints for POS system integration - PostgreSQL Version
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from src.rate_limit import limiter

import os


# Import our PostgreSQL database module
from src.database import test_connection

# Import our routers
from src.routers.members import router as members_router
from src.routers.sales import router as sales_router
from src.routers.products import router as products_router
from src.routers.inventory import router as inventory_router
from src.routers.bar import router as bar_router

app = FastAPI(
    title="Inventory & POS API",
    description="REST API for inventory, sales, and POS integration",
    version="1.0.0"
)

app.state.limiter = limiter

app.add_exception_handler(
    RateLimitExceeded,
    _rate_limit_exceeded_handler,
)

# Add CORS middleware to allow web browser connections
# allow_origins=["*"] and allow_credentials=True cannot be used together (browser security violation).
# Credentials (cookies/auth headers) are sent only to explicitly listed origins.
_allowed_origins = [o.strip() for o in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins or ["*"],
    allow_credentials=bool(_allowed_origins),  # only enable credentials when origins are explicit
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include our routers
app.include_router(members_router)
app.include_router(sales_router)
app.include_router(products_router)
app.include_router(inventory_router)
app.include_router(bar_router)

# Application endpoints

@app.get("/")
async def root():
    return {
    "message": "Inventory & POS API is running"
}

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return test_connection()


















if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
