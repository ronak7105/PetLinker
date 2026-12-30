from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=30)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: EmailStr
    role: str
    phone: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class PetResponse(BaseModel):
    id: int
    name: str
    species: str
    breed: str | None = None
    category: str
    shelter: str
    city: str
    state: str
    sex: str
    age_months: int
    description: str
    image_url: str | None = None
    status: str = "available"
    created_at: datetime
    application_count: int = 0
    favourite_count: int = 0


class PetSearchResponse(BaseModel):
    items: list[PetResponse]
    total: int
    page: int
    page_size: int
    pages: int


class PetDetail(PetResponse):
    shelter_email: str | None = None
    shelter_phone: str | None = None
    shelter_description: str | None = None


class PetCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    species: Literal["dog", "cat", "rabbit", "bird", "other"]
    breed_id: int | None = None
    category_id: int
    shelter_id: int
    sex: Literal["female", "male", "unknown"]
    age_months: int = Field(ge=0, le=360)
    description: str = Field(min_length=20)
    image_url: str | None = None


class PetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, min_length=20)
    status: Literal["available", "pending", "adopted", "inactive"] | None = None
    image_url: str | None = None


class ApplicationCreate(BaseModel):
    message: str = Field(min_length=20, max_length=2000)


class ApplicationResponse(BaseModel):
    id: int
    pet_id: int
    pet_name: str
    applicant_name: str
    status: str
    message: str
    submitted_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: int | None = None
    shelter: str


class ApplicationReview(BaseModel):
    status: Literal["under_review", "approved", "rejected"]
    note: str | None = Field(default=None, max_length=1000)


class ApplicationTimelineEvent(BaseModel):
    event_id: int
    application_id: int
    event_type: str
    from_status: str | None = None
    to_status: str
    changed_at: datetime
    changed_by: int | None = None
    note: str | None = None


class FavouriteResponse(BaseModel):
    pet_id: int
    created_at: datetime


class RecommendationResponse(PetResponse):
    match_score: int
    match_reason: str


class ShelterResponse(BaseModel):
    shelter_id: int
    shelter_name: str
    city: str
    state: str
    total_pets: int
    available_pets: int
    successful_adoptions: int
    adoption_rate: float


class StatsResponse(BaseModel):
    total_users: int
    total_pets: int
    available_pets: int
    pending_applications: int
    successful_adoptions: int
    monthly_adoptions: list[dict]
    total_applications: int = 0
    rejected_applications: int = 0
    adoption_success_rate: float = 0
    average_approval_hours: float = 0
    popular_breeds: list[dict] = Field(default_factory=list)
    popular_favourites: list[dict] = Field(default_factory=list)
    shelter_rankings: list[dict] = Field(default_factory=list)

