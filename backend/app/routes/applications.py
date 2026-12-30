from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import ApplicationResponse
from ..security import get_current_user

router = APIRouter()


@router.get("/me", response_model=list[ApplicationResponse])
def my_applications(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.execute(text("SELECT a.id, a.pet_id, p.name AS pet_name, u.full_name AS applicant_name, a.status, a.message, a.submitted_at, a.reviewed_at, s.name AS shelter FROM adoption_applications a JOIN pets p ON p.id = a.pet_id JOIN users u ON u.id = a.applicant_id JOIN shelters s ON s.id = p.shelter_id WHERE a.applicant_id = :user_id ORDER BY a.submitted_at DESC"), {"user_id": user["id"]}).mappings().all()

