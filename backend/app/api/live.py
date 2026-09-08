from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.services.live_pipeline import run_live_pipeline

router = APIRouter(prefix="/api/live", tags=["live"])


@router.post("/update")
def live_update(db: Session = Depends(get_db)):
    """
    Run the complete live FIRMS update pipeline.
    """

    try:
        return run_live_pipeline(db)

    except Exception as e:
        db.rollback()

        return {
            "status": "error",
            "pipeline": "live_update",
            "error": str(e),
        }