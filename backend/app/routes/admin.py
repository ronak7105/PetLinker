from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import ApplicationResponse, ApplicationReview, PetCreate, PetResponse, PetUpdate, StatsResponse
from ..security import require_admin

router = APIRouter()


@router.get("/stats", response_model=StatsResponse)
def stats(_: dict = Depends(require_admin), db: Session = Depends(get_db)):
    row = db.execute(text("SELECT (SELECT count(*) FROM users) AS total_users, (SELECT count(*) FROM pets) AS total_pets, (SELECT count(*) FROM pets WHERE status = 'available') AS available_pets, (SELECT count(*) FROM adoption_applications WHERE status = 'pending') AS pending_applications, (SELECT count(*) FROM adoption_history) AS successful_adoptions")).mappings().one()
    monthly = db.execute(text("SELECT date_trunc('month', adopted_at)::date AS month, count(*)::int AS adoptions FROM adoption_history GROUP BY 1 ORDER BY 1 DESC LIMIT 6")).mappings().all()
    return {**row, "monthly_adoptions": monthly}


@router.get("/applications", response_model=list[ApplicationResponse])
def all_applications(_: dict = Depends(require_admin), db: Session = Depends(get_db)):
    return db.execute(text("SELECT a.id, a.pet_id, p.name AS pet_name, u.full_name AS applicant_name, a.status, a.message, a.submitted_at, a.reviewed_at, s.name AS shelter FROM adoption_applications a JOIN pets p ON p.id = a.pet_id JOIN users u ON u.id = a.applicant_id JOIN shelters s ON s.id = p.shelter_id ORDER BY a.submitted_at DESC")).mappings().all()


def _pet_by_id(db: Session, pet_id: int):
    return db.execute(text("SELECT p.id, p.name, p.species, COALESCE(b.name, 'Unknown') AS breed, c.name AS category, s.name AS shelter, s.city, s.state, p.sex, p.age_months, p.description, p.image_url, p.status, p.created_at FROM pets p LEFT JOIN breeds b ON b.id=p.breed_id JOIN pet_categories c ON c.id=p.category_id JOIN shelters s ON s.id=p.shelter_id WHERE p.id=:id"), {"id": pet_id}).mappings().first()


@router.post("/pets", response_model=PetResponse, status_code=status.HTTP_201_CREATED)
def create_pet(payload: PetCreate, _: dict = Depends(require_admin), db: Session = Depends(get_db)):
    pet_id = db.execute(text("INSERT INTO pets(name, species, breed_id, category_id, shelter_id, sex, age_months, description, image_url) VALUES (:name, :species, :breed_id, :category_id, :shelter_id, :sex, :age_months, :description, :image_url) RETURNING id"), payload.model_dump()).scalar_one()
    db.commit()
    return _pet_by_id(db, pet_id)


@router.patch("/pets/{pet_id}", response_model=PetResponse)
def update_pet(pet_id: int, payload: PetUpdate, _: dict = Depends(require_admin), db: Session = Depends(get_db)):
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(400, "No fields to update")
    assignments = ", ".join(f"{key} = :{key}" for key in data)
    data["id"] = pet_id
    result = db.execute(text(f"UPDATE pets SET {assignments} WHERE id = :id"), data)
    if result.rowcount == 0:
        raise HTTPException(404, "Pet not found")
    db.commit()
    return _pet_by_id(db, pet_id)


@router.delete("/pets/{pet_id}", status_code=204)
def delete_pet(pet_id: int, _: dict = Depends(require_admin), db: Session = Depends(get_db)):
    result = db.execute(text("DELETE FROM pets WHERE id = :id AND status = 'inactive'"), {"id": pet_id})
    if result.rowcount == 0:
        raise HTTPException(409, "Only inactive pets can be deleted")
    db.commit()


@router.patch("/applications/{application_id}", response_model=ApplicationResponse)
def review_application(application_id: int, payload: ApplicationReview, admin: dict = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        application = db.execute(text("SELECT a.id, a.pet_id, a.applicant_id, p.shelter_id FROM adoption_applications a JOIN pets p ON p.id = a.pet_id WHERE a.id = :id AND a.status = 'pending' FOR UPDATE OF a, p"), {"id": application_id}).mappings().first()
        if not application:
            raise HTTPException(409, "Application is missing or has already been reviewed")
        if payload.status == "approved":
            pet = db.execute(text("SELECT id FROM pets WHERE id = :id AND status = 'available' FOR UPDATE"), {"id": application["pet_id"]}).first()
            if not pet:
                raise HTTPException(409, "Pet is no longer available")
            db.execute(text("UPDATE adoption_applications SET status='approved', reviewed_at=now(), reviewed_by=:admin WHERE id=:id"), {"admin": admin["id"], "id": application_id})
            db.execute(text("UPDATE pets SET status='adopted', adopted_at=now() WHERE id=:id"), {"id": application["pet_id"]})
            db.execute(text("INSERT INTO adoption_history(application_id, pet_id, adopter_id, shelter_id) VALUES (:application_id, :pet_id, :adopter_id, :shelter_id)"), {"application_id": application_id, "pet_id": application["pet_id"], "adopter_id": application["applicant_id"], "shelter_id": application["shelter_id"]})
            db.execute(text("UPDATE adoption_applications SET status='rejected', reviewed_at=now(), reviewed_by=:admin WHERE pet_id=:pet_id AND id<>:id AND status='pending'"), {"admin": admin["id"], "pet_id": application["pet_id"], "id": application_id})
        else:
            db.execute(text("UPDATE adoption_applications SET status='rejected', reviewed_at=now(), reviewed_by=:admin WHERE id=:id"), {"admin": admin["id"], "id": application_id})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return db.execute(text("SELECT a.id, a.pet_id, p.name AS pet_name, u.full_name AS applicant_name, a.status, a.message, a.submitted_at, a.reviewed_at, s.name AS shelter FROM adoption_applications a JOIN pets p ON p.id=a.pet_id JOIN users u ON u.id=a.applicant_id JOIN shelters s ON s.id=p.shelter_id WHERE a.id=:id"), {"id": application_id}).mappings().one()

