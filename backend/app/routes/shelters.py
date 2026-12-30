from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import ShelterResponse

router = APIRouter()


@router.get("", response_model=list[ShelterResponse])
def list_shelters(db: Session = Depends(get_db)):
    return db.execute(text("SELECT shelter_id, shelter_name, city, state, total_pets, available_pets, successful_adoptions, adoption_rate FROM shelter_statistics ORDER BY adoption_rate DESC, shelter_name")).mappings().all()


@router.get("/{shelter_id}")
def get_shelter(shelter_id: int, db: Session = Depends(get_db)):
    shelter = db.execute(text("SELECT s.id AS shelter_id, s.name AS shelter_name, s.city, s.state, s.email, s.phone, s.description, ss.total_pets, ss.available_pets, ss.successful_adoptions, ss.adoption_rate FROM shelters s JOIN shelter_statistics ss ON ss.shelter_id = s.id WHERE s.id = :id"), {"id": shelter_id}).mappings().first()
    if not shelter:
        raise HTTPException(status_code=404, detail="Shelter not found")
    pets = db.execute(text("SELECT id, name, species, breed, category, sex, age_months, image_url, status FROM pet_discovery WHERE shelter_id = :id ORDER BY status, created_at DESC"), {"id": shelter_id}).mappings().all()
    return {**dict(shelter), "pets": pets}
