import os
import sqlite3
import logging
from contextlib import contextmanager
from pathlib import Path
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Configures the path relative to this script
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "videos.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"

def init_env():
    """Load environment variables if not already loaded."""
    if not os.getenv("DB_PATH"):
        load_dotenv(BASE_DIR / ".env")

@contextmanager
def get_db_connection():
    """
    Context manager for database connections.
    Properly handles commit/rollback and connection closing.
    """
    init_env()
    db_path = os.getenv("DB_PATH", str(DEFAULT_DB_PATH))
    conn = sqlite3.connect(db_path)
    
    # Enable associative array-like row access
    conn.row_factory = sqlite3.Row
    
    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def initialize_db():
    """Creates the tables if they don't exist based on schema.sql."""
    init_env()
    
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schema file not found at {SCHEMA_PATH}")
        
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()
        
    with get_db_connection() as conn:
        # Split schema into statements
        statements = [stmt.strip() for stmt in schema_sql.split(';') if stmt.strip()]
        for stmt in statements:
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError as e:
                if "duplicate column name" in str(e):
                    logger.warning(f"Ignoring duplicate column error: {e}")
                else:
                    raise
        print(f"Database initialized at {os.getenv('DB_PATH', DEFAULT_DB_PATH)}")

if __name__ == "__main__":
    # Test initialization when run directly
    initialize_db()
