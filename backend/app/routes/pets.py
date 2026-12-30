from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import ApplicationCreate, PetDetail, PetResponse
from ..security import get_current_user

router = APIRouter()
PET_SELECT = "SELECT p.id, p.name, p.species, COALESCE(b.name, 'Unknown') AS breed, c.name AS category, s.name AS shelter, s.city, s.state, p.sex, p.age_months, p.description, p.image_url, p.status, p.created_at FROM pets p LEFT JOIN breeds b ON b.id = p.breed_id JOIN pet_categories c ON c.id = p.category_id JOIN shelters s ON s.id = p.shelter_id"


@router.get("", response_model=list[PetResponse])
def list_pets(search: str | None = None, species: str | None = None, sex: str | None = None, category_id: int | None = None, shelter_id: int | None = None, sort: str = Query("newest", pattern="^(newest|oldest|name|age)$"), page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=50), db: Session = Depends(get_db)):
    filters = ["p.status = 'available'"]
    params: dict = {"limit": page_size, "offset": (page - 1) * page_size}
    if search:
        filters.append("(p.name ILIKE :search OR b.name ILIKE :search OR p.description ILIKE :search)"); params["search"] = f"%{search}%"
    if species:
        filters.append("p.species = :species"); params["species"] = species
    if sex:
        filters.append("p.sex = :sex"); params["sex"] = sex
    if category_id:
        filters.append("p.category_id = :category_id"); params["category_id"] = category_id
    if shelter_id:
        filters.append("p.shelter_id = :shelter_id"); params["shelter_id"] = shelter_id
    order = {"newest": "p.created_at DESC", "oldest": "p.created_at ASC", "name": "p.name ASC", "age": "p.age_months ASC"}[sort]
    return db.execute(text(f"{PET_SELECT} WHERE {' AND '.join(filters)} ORDER BY {order} LIMIT :limit OFFSET :offset"), params).mappings().all()


@router.get("/{pet_id}", response_model=PetDetail)
def get_pet(pet_id: int, db: Session = Depends(get_db)):
    query = PET_SELECT.replace("p.created_at", "p.created_at, s.email AS shelter_email, s.phone AS shelter_phone, s.description AS shelter_description")
    row = db.execute(text(f"{query} WHERE p.id = :pet_id"), {"pet_id": pet_id}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Pet not found")
    return row


@router.post("/{pet_id}/applications", status_code=status.HTTP_201_CREATED)
def apply_for_pet(pet_id: int, payload: ApplicationCreate, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        row = db.execute(text("INSERT INTO adoption_applications(pet_id, applicant_id, message) SELECT :pet_id, :user_id, :message WHERE EXISTS (SELECT 1 FROM pets WHERE id = :pet_id AND status = 'available') RETURNING id, pet_id, status, submitted_at"), {"pet_id": pet_id, "user_id": user["id"], "message": payload.message}).mappings().first()
        if not row:
            db.rollback()
            raise HTTPException(status_code=409, detail="This pet is no longer available")
        db.commit()
        return row
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        if "duplicate key" in str(exc).lower():
            raise HTTPException(status_code=409, detail="You already applied for this pet")
        raise

