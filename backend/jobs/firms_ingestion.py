import logging
import sys
import os

# Allow running this script directly with `python jobs/firms_ingestion.py`
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database.connection import SessionLocal
from app.services.firms_service import run_ingestion

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def main():
    db = SessionLocal()
    try:
        summary = run_ingestion(db)
        print("Ingestion summary:", summary)
    finally:
        db.close()


if __name__ == "__main__":
    main()