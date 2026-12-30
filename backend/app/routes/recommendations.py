from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import RecommendationResponse
from ..security import get_current_user

router = APIRouter()


@router.get("", response_model=list[RecommendationResponse])
def recommendations(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    query = text("""
        WITH interests AS (
            SELECT p.breed_id, p.category_id, p.shelter_id
            FROM favourites f JOIN pets p ON p.id = f.pet_id
            WHERE f.user_id = :user_id
            UNION ALL
            SELECT p.breed_id, p.category_id, p.shelter_id
            FROM adoption_applications a JOIN pets p ON p.id = a.pet_id
            WHERE a.applicant_id = :user_id
        )
        SELECT d.id, d.name, d.species, d.breed, d.category, d.shelter, d.city, d.state, d.sex,
               d.age_months, d.description, d.image_url, d.status, d.created_at,
               d.application_count, d.favourite_count,
               (CASE WHEN EXISTS (SELECT 1 FROM interests i WHERE i.breed_id IS NOT NULL AND i.breed_id = d.breed_id) THEN 3 ELSE 0 END
                + CASE WHEN EXISTS (SELECT 1 FROM interests i WHERE i.category_id = d.category_id) THEN 2 ELSE 0 END
                + CASE WHEN EXISTS (SELECT 1 FROM interests i WHERE i.shelter_id = d.shelter_id) THEN 1 ELSE 0 END) AS match_score,
               concat_ws(', ',
                   CASE WHEN EXISTS (SELECT 1 FROM interests i WHERE i.breed_id IS NOT NULL AND i.breed_id = d.breed_id) THEN 'similar breed' END,
                   CASE WHEN EXISTS (SELECT 1 FROM interests i WHERE i.category_id = d.category_id) THEN 'similar care profile' END,
                   CASE WHEN EXISTS (SELECT 1 FROM interests i WHERE i.shelter_id = d.shelter_id) THEN 'same shelter area' END
               ) AS match_reason
        FROM pet_discovery d
        WHERE d.status = 'available'
          AND NOT EXISTS (SELECT 1 FROM favourites f WHERE f.user_id = :user_id AND f.pet_id = d.id)
          AND NOT EXISTS (SELECT 1 FROM adoption_applications a WHERE a.applicant_id = :user_id AND a.pet_id = d.id)
        ORDER BY match_score DESC, d.favourite_count DESC, d.created_at DESC
        LIMIT 12
    """)
    rows = db.execute(query, {"user_id": user["id"]}).mappings().all()
    return [{**dict(row), "match_reason": row["match_reason"] or "Popular with adopters"} for row in rows]
