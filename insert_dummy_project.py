import os
import sys
sys.path.insert(0, os.path.abspath("."))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.config import settings
from src.db.models import Project
import uuid

def main():
    engine = create_engine(settings.internal_db_url)
    Session = sessionmaker(bind=engine)
    session = Session()
    
    project_id = uuid.UUID('00000000-0000-0000-0000-000000000000')
    existing = session.query(Project).filter_by(id=project_id).first()
    if not existing:
        dummy_project = Project(
            id=project_id,
            name='Default Project',
            db_dialect='postgresql',
            db_host='localhost',
            db_port=5432,
            db_name='dummy',
            db_user='dummy',
            db_password='dummy'
        )
        session.add(dummy_project)
        session.commit()
        print("Inserted default project successfully!")
    else:
        print("Default project already exists.")
        
if __name__ == "__main__":
    main()
