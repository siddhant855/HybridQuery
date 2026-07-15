import os
import sys
sys.path.insert(0, os.path.abspath("."))

from sqlalchemy import create_engine, text
from src.config import settings
from src.db.models import create_all_tables

def main():
    engine = create_engine(settings.internal_db_url)
    
    print("Creating vector extension...")
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
        conn.commit()
        
    print("Creating tables...")
    create_all_tables(engine)
    print("Database tables created successfully!")

if __name__ == "__main__":
    main()
