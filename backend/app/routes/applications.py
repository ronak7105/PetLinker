from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import ApplicationResponse, ApplicationTimelineEvent
from ..security import get_current_user

router = APIRouter()


APPLICATION_SELECT = """SELECT a.id, a.pet_id, p.name AS pet_name, u.full_name AS applicant_name,
       a.status, a.message, a.submitted_at, a.reviewed_at, a.reviewed_by, s.name AS shelter
FROM adoption_applications a
JOIN pets p ON p.id = a.pet_id
JOIN users u ON u.id = a.applicant_id
JOIN shelters s ON s.id = p.shelter_id"""


@router.get("/me", response_model=list[ApplicationResponse])
def my_applications(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.execute(text(f"{APPLICATION_SELECT} WHERE a.applicant_id = :user_id ORDER BY a.submitted_at DESC"), {"user_id": user["id"]}).mappings().all()


@router.get("/{application_id}/timeline", response_model=list[ApplicationTimelineEvent])
def application_timeline(application_id: int, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    owner = db.execute(text("SELECT applicant_id FROM adoption_applications WHERE id = :id"), {"id": application_id}).scalar()
    if owner is None:
        raise HTTPException(status_code=404, detail="Application not found")
    if owner != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="You can only view your own application timeline")
    return db.execute(text("SELECT event_id, application_id, event_type, from_status, to_status, changed_at, changed_by, note FROM application_timeline WHERE application_id = :id ORDER BY changed_at, event_id"), {"id": application_id}).mappings().all()


@router.post("/{application_id}/withdraw", response_model=ApplicationResponse)
def withdraw_application(application_id: int, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    result = db.execute(text("UPDATE adoption_applications SET status = 'withdrawn', reviewed_at = now(), reviewed_by = NULL WHERE id = :id AND applicant_id = :user_id AND status::text IN ('pending', 'under_review')"), {"id": application_id, "user_id": user["id"]})
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=409, detail="Only your pending or under-review applications can be withdrawn")
    db.commit()
    return db.execute(text(f"{APPLICATION_SELECT} WHERE a.id = :id"), {"id": application_id}).mappings().one()
