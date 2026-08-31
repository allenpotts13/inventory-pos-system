"""
Database connection and query utilities for PostgreSQL
"""
import psycopg2
from psycopg2.extras import RealDictCursor
import os
from typing import Optional, List, Dict, Any
from contextlib import contextmanager
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables from project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=True)

# Database connection string - will be overridden by environment variable in production
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL environment variable is not set."
    )

def get_connection():
    """Get a PostgreSQL database connection"""
    try:
        conn = psycopg2.connect(DATABASE_URL)
        return conn
    except Exception as e:
        print(f"Database connection error: {e}")
        raise

@contextmanager
def transaction():
    conn = get_connection()

    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)

        yield conn, cursor

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

def run_query(query: str, params: tuple = None, fetchone: bool = False, fetchall: bool = False) -> Optional[Any]:
    """
    Execute a query and return results
    
    Args:
        query: SQL query string
        params: Query parameters tuple
        fetchone: Return single row as dict
        fetchall: Return all rows as list of dicts
    
    Returns:
        Query results or None
    """
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        if params:
            cursor.execute(query, params)
        else:
            cursor.execute(query)
        
        if fetchone:
            result = cursor.fetchone()
            conn.commit()  # Commit for INSERT...RETURNING queries
            return dict(result) if result else None
        elif fetchall:
            results = cursor.fetchall()
            conn.commit()  # Commit for SELECT queries that modify data
            return [dict(row) for row in results] if results else []
        else:
            # For INSERT/UPDATE/DELETE operations
            conn.commit()
            return cursor.rowcount
            
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Query error: {e}")
        print(f"Query: {query}")
        print(f"Params: {params}")
        raise
    finally:
        if conn:
            conn.close()

def test_connection():
    """Test database connection and return status"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT version();")
        version = cursor.fetchone()[0]
        conn.close()
        
        return {
            "status": "connected",
            "database": "PostgreSQL (Neon)",
            "version": version[:50] + "..." if len(version) > 50 else version
        }
    except Exception as e:
        return {
            "status": "error",
            "database": "PostgreSQL (Neon)",
            "error": str(e)
        }