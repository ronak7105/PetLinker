from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import PetResponse
from ..security import get_current_user

router = APIRouter()
PET_COLUMNS = "d.id, d.name, d.species, d.breed, d.category, d.shelter, d.city, d.state, d.sex, d.age_months, d.description, d.image_url, d.status, d.created_at, d.application_count, d.favourite_count"


@router.get("", response_model=list[PetResponse])
def my_favourites(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.execute(text(f"SELECT {PET_COLUMNS} FROM favourites f JOIN pet_discovery d ON d.id = f.pet_id WHERE f.user_id = :user_id ORDER BY f.created_at DESC"), {"user_id": user["id"]}).mappings().all()


@router.get("/popular", response_model=list[PetResponse])
def popular_favourites(db: Session = Depends(get_db)):
    return db.execute(text(f"SELECT {PET_COLUMNS} FROM pet_discovery d WHERE d.status = 'available' ORDER BY d.favourite_count DESC, d.application_count DESC, d.created_at DESC LIMIT 10")).mappings().all()
