from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import ApplicationResponse, ApplicationReview, PetCreate, PetResponse, PetUpdate, StatsResponse
from ..security import require_admin

router = APIRouter()
APPLICATION_SELECT = """SELECT a.id, a.pet_id, p.name AS pet_name, u.full_name AS applicant_name,
       a.status, a.message, a.submitted_at, a.reviewed_at, a.reviewed_by, s.name AS shelter
FROM adoption_applications a
JOIN pets p ON p.id = a.pet_id
JOIN users u ON u.id = a.applicant_id
JOIN shelters s ON s.id = p.shelter_id"""


@router.get("/stats", response_model=StatsResponse)
def stats(_: dict = Depends(require_admin), db: Session = Depends(get_db)):
    row = db.execute(text("""
        SELECT
            (SELECT count(*) FROM users) AS total_users,
            (SELECT count(*) FROM pets) AS total_pets,
            (SELECT count(*) FROM pets WHERE status = 'available') AS available_pets,
            (SELECT count(*) FROM adoption_applications WHERE status::text IN ('pending', 'under_review')) AS pending_applications,
            (SELECT count(*) FROM adoption_applications) AS total_applications,
            (SELECT count(*) FROM adoption_applications WHERE status = 'rejected') AS rejected_applications,
            (SELECT count(*) FROM adoption_history) AS successful_adoptions,
            COALESCE((SELECT ROUND(100.0 * count(*) / NULLIF((SELECT count(*) FROM pets), 0), 2) FROM adoption_history), 0) AS adoption_success_rate,
            COALESCE((SELECT ROUND(AVG(EXTRACT(EPOCH FROM reviewed_at - submitted_at) / 3600)::numeric, 2) FROM adoption_applications WHERE reviewed_at IS NOT NULL), 0) AS average_approval_hours
    """)).mappings().one()
    monthly = db.execute(text("SELECT date_trunc('month', adopted_at)::date AS month, count(*)::int AS adoptions FROM adoption_history GROUP BY 1 ORDER BY 1 DESC LIMIT 12")).mappings().all()
    popular_breeds = db.execute(text("""
        SELECT COALESCE(b.name, 'Unknown') AS breed, count(a.id)::int AS application_count
        FROM pets p LEFT JOIN breeds b ON b.id = p.breed_id
        LEFT JOIN adoption_applications a ON a.pet_id = p.id
        GROUP BY b.name ORDER BY application_count DESC, breed LIMIT 8
    """)).mappings().all()
    popular_favourites = db.execute(text("""
        SELECT id AS pet_id, name, favourite_count::int, application_count::int
        FROM pet_discovery ORDER BY favourite_count DESC, application_count DESC, name LIMIT 8
    """)).mappings().all()
    shelter_rankings = db.execute(text("""
        SELECT shelter_id, shelter_name, city, state, total_pets, available_pets, successful_adoptions,
               adoption_rate, DENSE_RANK() OVER (ORDER BY adoption_rate DESC) AS adoption_rank
        FROM shelter_statistics ORDER BY adoption_rank, shelter_name
    """)).mappings().all()
    return {**row, "monthly_adoptions": monthly, "popular_breeds": popular_breeds,
            "popular_favourites": popular_favourites, "shelter_rankings": shelter_rankings}


@router.get("/applications", response_model=list[ApplicationResponse])
def all_applications(status_filter: str | None = Query(None, alias="status"), pet_id: int | None = None,
                     applicant_id: int | None = None, from_date: date | None = None, to_date: date | None = None,
                     _: dict = Depends(require_admin), db: Session = Depends(get_db)):
    filters = []
    params = {}
    for key, clause, value in (("status", "a.status::text = :status", status_filter), ("pet_id", "a.pet_id = :pet_id", pet_id),
                               ("applicant_id", "a.applicant_id = :applicant_id", applicant_id),
                               ("from_date", "a.submitted_at >= :from_date", from_date), ("to_date", "a.submitted_at < :to_date + interval '1 day'", to_date)):
        if value is not None:
            filters.append(clause)
            params[key] = value
    where = f" WHERE {' AND '.join(filters)}" if filters else ""
    return db.execute(text(f"{APPLICATION_SELECT}{where} ORDER BY a.submitted_at DESC"), params).mappings().all()


@router.get("/audit")
def audit_log(limit: int = Query(100, ge=1, le=500), _: dict = Depends(require_admin), db: Session = Depends(get_db)):
    return db.execute(text("SELECT a.id, a.action, a.entity_type, a.entity_id, a.details, a.created_at, u.full_name AS admin_name FROM admin_action_audit a LEFT JOIN users u ON u.id = a.admin_id ORDER BY a.created_at DESC LIMIT :limit"), {"limit": limit}).mappings().all()


def _pet_by_id(db: Session, pet_id: int):
    return db.execute(text("SELECT d.id, d.name, d.species, d.breed, d.category, d.shelter, d.city, d.state, d.sex, d.age_months, d.description, d.image_url, d.status, d.created_at, d.application_count, d.favourite_count FROM pet_discovery d WHERE d.id = :id"), {"id": pet_id}).mappings().first()


def _audit(db: Session, admin_id: int, action: str, entity_type: str, entity_id: int | None, details: dict):
    db.execute(text("INSERT INTO admin_action_audit(admin_id, action, entity_type, entity_id, details) VALUES (:admin_id, :action, :entity_type, :entity_id, CAST(:details AS jsonb))"), {"admin_id": admin_id, "action": action, "entity_type": entity_type, "entity_id": entity_id, "details": __import__('json').dumps(details)})


@router.post("/pets", response_model=PetResponse, status_code=status.HTTP_201_CREATED)
def create_pet(payload: PetCreate, admin: dict = Depends(require_admin), db: Session = Depends(get_db)):
    pet_id = db.execute(text("INSERT INTO pets(name, species, breed_id, category_id, shelter_id, sex, age_months, description, image_url) VALUES (:name, :species, :breed_id, :category_id, :shelter_id, :sex, :age_months, :description, :image_url) RETURNING id"), payload.model_dump()).scalar_one()
    _audit(db, admin["id"], "create", "pet", pet_id, {"name": payload.name})
    db.commit()
    return _pet_by_id(db, pet_id)


@router.patch("/pets/{pet_id}", response_model=PetResponse)
def update_pet(pet_id: int, payload: PetUpdate, admin: dict = Depends(require_admin), db: Session = Depends(get_db)):
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(400, "No fields to update")
    assignments = ", ".join(f"{key} = :{key}" for key in data)
    data["id"] = pet_id
    result = db.execute(text(f"UPDATE pets SET {assignments} WHERE id = :id"), data)
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(404, "Pet not found")
    _audit(db, admin["id"], "update", "pet", pet_id, data)
    db.commit()
    return _pet_by_id(db, pet_id)


@router.delete("/pets/{pet_id}", status_code=204)
def delete_pet(pet_id: int, admin: dict = Depends(require_admin), db: Session = Depends(get_db)):
    result = db.execute(text("DELETE FROM pets WHERE id = :id AND status = 'inactive'"), {"id": pet_id})
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(409, "Only inactive pets can be deleted")
    _audit(db, admin["id"], "delete", "pet", pet_id, {})
    db.commit()


@router.patch("/applications/{application_id}", response_model=ApplicationResponse)
def review_application(application_id: int, payload: ApplicationReview, admin: dict = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        application = db.execute(text("SELECT a.id, a.pet_id, a.applicant_id, p.shelter_id FROM adoption_applications a JOIN pets p ON p.id = a.pet_id WHERE a.id = :id AND a.status::text IN ('pending', 'under_review') FOR UPDATE OF a, p"), {"id": application_id}).mappings().first()
        if not application:
            raise HTTPException(409, "Application is missing or has already been reviewed")
        if payload.status == "approved":
            pet = db.execute(text("SELECT id FROM pets WHERE id = :id AND status = 'available' FOR UPDATE"), {"id": application["pet_id"]}).first()
            if not pet:
                raise HTTPException(409, "Pet is no longer available")
            db.execute(text("UPDATE adoption_applications SET status='approved', reviewed_at=now(), reviewed_by=:admin WHERE id=:id"), {"admin": admin["id"], "id": application_id})
            db.execute(text("UPDATE pets SET status='adopted', adopted_at=now() WHERE id=:id"), {"id": application["pet_id"]})
            db.execute(text("INSERT INTO adoption_history(application_id, pet_id, adopter_id, shelter_id) VALUES (:application_id, :pet_id, :adopter_id, :shelter_id)"), {"application_id": application_id, "pet_id": application["pet_id"], "adopter_id": application["applicant_id"], "shelter_id": application["shelter_id"]})
            db.execute(text("UPDATE adoption_applications SET status='rejected', reviewed_at=now(), reviewed_by=:admin WHERE pet_id=:pet_id AND id<>:id AND status::text IN ('pending', 'under_review')"), {"admin": admin["id"], "pet_id": application["pet_id"], "id": application_id})
        else:
            db.execute(text("UPDATE adoption_applications SET status=:status, reviewed_at=CASE WHEN :status='rejected' THEN now() ELSE reviewed_at END, reviewed_by=:admin WHERE id=:id"), {"status": payload.status, "admin": admin["id"], "id": application_id})
        _audit(db, admin["id"], f"application_{payload.status}", "adoption_application", application_id, {"note": payload.note})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return db.execute(text(f"{APPLICATION_SELECT} WHERE a.id=:id"), {"id": application_id}).mappings().one()
