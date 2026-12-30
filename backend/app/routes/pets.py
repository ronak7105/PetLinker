from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import ApplicationCreate, FavouriteResponse, PetDetail, PetResponse, PetSearchResponse
from ..security import get_current_user

router = APIRouter()
PET_COLUMNS = "d.id, d.name, d.species, d.breed, d.category, d.shelter, d.city, d.state, d.sex, d.age_months, d.description, d.image_url, d.status, d.created_at, d.application_count, d.favourite_count"


def _search_rows(db: Session, params: dict, page: int, page_size: int):
    filters = ["d.status = :status"]
    query_params = {"status": params.get("status", "available"), "limit": page_size, "offset": (page - 1) * page_size}
    for key, clause, value in (
        ("search", "(d.name ILIKE :search OR d.breed ILIKE :search OR d.description ILIKE :search OR d.category ILIKE :search)", params.get("search")),
        ("species", "d.species = :species", params.get("species")),
        ("sex", "d.sex = :sex", params.get("sex")),
        ("breed", "d.breed ILIKE :breed", params.get("breed")),
        ("location", "(d.city ILIKE :location OR d.state ILIKE :location)", params.get("location")),
    ):
        if value:
            filters.append(clause)
            query_params[key] = f"%{value}%" if key in {"search", "breed", "location"} else value
    for key in ("category_id", "shelter_id"):
        if params.get(key):
            filters.append(f"d.{key} = :{key}")
            query_params[key] = params[key]
    if params.get("min_age_months") is not None:
        filters.append("d.age_months >= :min_age_months")
        query_params["min_age_months"] = params["min_age_months"]
    if params.get("max_age_months") is not None:
        filters.append("d.age_months <= :max_age_months")
        query_params["max_age_months"] = params["max_age_months"]
    order = {
        "newest": "d.created_at DESC", "oldest": "d.created_at ASC", "name": "d.name ASC", "age": "d.age_months ASC",
        "popularity": "d.favourite_count DESC, d.application_count DESC, d.created_at DESC",
        "applications": "d.application_count DESC, d.favourite_count DESC, d.created_at DESC",
    }[params.get("sort", "newest")]
    where = " AND ".join(filters)
    total = db.execute(text(f"SELECT count(*) FROM pet_discovery d WHERE {where}"), query_params).scalar_one()
    rows = db.execute(text(f"SELECT {PET_COLUMNS} FROM pet_discovery d WHERE {where} ORDER BY {order} LIMIT :limit OFFSET :offset"), query_params).mappings().all()
    return rows, total


@router.get("/search", response_model=PetSearchResponse)
def search_pets(search: str | None = None, species: str | None = None, sex: str | None = None, breed: str | None = None,
                category_id: int | None = None, shelter_id: int | None = None, location: str | None = None,
                min_age_months: int | None = Query(None, ge=0, le=360), max_age_months: int | None = Query(None, ge=0, le=360),
                status_filter: str = Query("available", alias="status", pattern="^(available|pending|adopted|inactive)$"),
                sort: str = Query("newest", pattern="^(newest|oldest|name|age|popularity|applications)$"),
                page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=50), db: Session = Depends(get_db)):
    if min_age_months is not None and max_age_months is not None and min_age_months > max_age_months:
        raise HTTPException(status_code=422, detail="Minimum age cannot exceed maximum age")
    rows, total = _search_rows(db, locals() | {"status": status_filter}, page, page_size)
    return {"items": rows, "total": total, "page": page, "page_size": page_size, "pages": (total + page_size - 1) // page_size}


@router.get("", response_model=list[PetResponse])
def list_pets(search: str | None = None, species: str | None = None, sex: str | None = None, category_id: int | None = None,
              shelter_id: int | None = None, sort: str = Query("newest", pattern="^(newest|oldest|name|age|popularity|applications)$"),
              page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=50), db: Session = Depends(get_db)):
    rows, _ = _search_rows(db, locals() | {"status": "available"}, page, page_size)
    return rows


@router.get("/{pet_id}", response_model=PetDetail)
def get_pet(pet_id: int, db: Session = Depends(get_db)):
    row = db.execute(text(f"SELECT {PET_COLUMNS}, s.email AS shelter_email, s.phone AS shelter_phone, s.description AS shelter_description FROM pet_discovery d JOIN shelters s ON s.id = d.shelter_id WHERE d.id = :pet_id"), {"pet_id": pet_id}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Pet not found")
    return row


@router.post("/{pet_id}/favourite", response_model=FavouriteResponse, status_code=status.HTTP_201_CREATED)
def add_favourite(pet_id: int, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        row = db.execute(text("INSERT INTO favourites(user_id, pet_id) SELECT :user_id, id FROM pets WHERE id = :pet_id RETURNING pet_id, created_at"), {"user_id": user["id"], "pet_id": pet_id}).mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Pet not found")
        db.commit()
        return row
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Pet is already in your favourites")


@router.delete("/{pet_id}/favourite", status_code=status.HTTP_204_NO_CONTENT)
def remove_favourite(pet_id: int, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(text("DELETE FROM favourites WHERE user_id = :user_id AND pet_id = :pet_id"), {"user_id": user["id"], "pet_id": pet_id})
    db.commit()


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
            raise HTTPException(status_code=409, detail="You already have an active application for this pet")
        raise
