from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import LoginRequest, Token, UserCreate, UserResponse
from ..security import create_access_token, hash_password, verify_password

router = APIRouter()


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    try:
        values = payload.model_dump(exclude={"password"})
        values["password_hash"] = hash_password(payload.password)
        row = db.execute(text("INSERT INTO users(full_name, email, password_hash, phone) VALUES (:full_name, :email, :password_hash, :phone) RETURNING id, full_name, email, role, phone"), values).mappings().one()
        db.commit()
        return row
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists")


@router.post("/login", response_model=Token)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    row = db.execute(text("SELECT id, full_name, email, role, phone, password_hash FROM users WHERE email = :email"), {"email": payload.email}).mappings().first()
    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    user = {key: row[key] for key in ("id", "full_name", "email", "role", "phone")}
    return {"access_token": create_access_token(row["id"], row["role"]), "user": user}

