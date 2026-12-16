from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from .models import User
from .security import verify_password, create_token
from .deps import get_db, get_current_user
from .permissions import PERMISSIONS, can

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/login")
def login(data: LoginIn, db=Depends(get_db)):
    user = db.query(User).filter(User.email == data.email).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Wrong email or password")

    token = create_token(user.id, user.role)
    return {"access_token": token, "role": user.role, "name": user.name}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "name": user.name, "role": user.role}



@router.get("/permissions")
def my_permissions(user: User = Depends(get_current_user)):
    return {action: can(user.role, action) for action in PERMISSIONS}