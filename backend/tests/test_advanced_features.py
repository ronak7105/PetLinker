import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import engine
from app.main import app


@pytest.fixture(scope="module")
def database_ready():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1 FROM pet_discovery LIMIT 1"))
    except Exception as exc:
        pytest.skip(f"local PostgreSQL is unavailable: {exc}")


@pytest.fixture()
def client(database_ready):
    return TestClient(app)


def _maya_token(client):
    response = client.post("/api/auth/login", json={"email": "maya@example.com", "password": "PetLinker123!"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_advanced_search_returns_metadata_and_shelters(client):
    search = client.get("/api/pets/search", params={"sort": "popularity", "page": 1, "page_size": 2})
    assert search.status_code == 200
    payload = search.json()
    assert payload["total"] >= len(payload["items"])
    assert payload["pages"] >= 1
    assert "favourite_count" in payload["items"][0]

    shelters = client.get("/api/shelters")
    assert shelters.status_code == 200
    assert shelters.json()


def test_favourite_round_trip_and_recommendations(client):
    headers = _maya_token(client)
    add = client.post("/api/pets/1/favourite", headers=headers)
    assert add.status_code in (201, 409)
    favourites = client.get("/api/favourites", headers=headers)
    assert favourites.status_code == 200
    assert any(item["id"] == 1 for item in favourites.json())
    recommendations = client.get("/api/recommendations", headers=headers)
    assert recommendations.status_code == 200
    assert all("match_score" in item and "match_reason" in item for item in recommendations.json())
    remove = client.delete("/api/pets/1/favourite", headers=headers)
    assert remove.status_code == 204


def test_status_transition_trigger_rejects_reopening_application(database_ready):
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            pet_id = connection.execute(text("SELECT id FROM pets WHERE status = 'available' ORDER BY id LIMIT 1")).scalar_one()
            application_id = connection.execute(text("""
                INSERT INTO adoption_applications(pet_id, applicant_id, message)
                VALUES (:pet_id, (SELECT id FROM users WHERE email = 'maya@example.com'), 'Temporary database integrity test application.')
                RETURNING id
            """), {"pet_id": pet_id}).scalar_one()
            connection.execute(text("UPDATE adoption_applications SET status = 'under_review' WHERE id = :id"), {"id": application_id})
            with pytest.raises(DBAPIError):
                connection.execute(text("UPDATE adoption_applications SET status = 'pending' WHERE id = :id"), {"id": application_id})
        finally:
            transaction.rollback()
