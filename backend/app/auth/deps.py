from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from .security import SECRET_KEY, ALGORITHM
from .models import SessionLocal, User
from .permissions import can

bearer = HTTPBearer()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(bearer),
    db=Depends(get_db),
):
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user or not user.active:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def require_role(*allowed_roles):
    def checker(user: User = Depends(get_current_user)):
        if user.role not in allowed_roles:
            raise HTTPException(status_code=403, detail="Not allowed for your role")
        return user
    return checker





def require_permission(action: str):
    def checker(user: User = Depends(get_current_user)):
        if not can(user.role, action):
            raise HTTPException(status_code=403, detail="Not allowed for your role")
        return user
    return checker