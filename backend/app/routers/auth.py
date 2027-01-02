from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..auth import CurrentUser, get_current_user
from ..db import get_conn

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class AuthUserResponse(BaseModel):
    id: str
    firebase_uid: str
    email: str | None = None
    is_guest: bool
    display_name: str | None = None


@router.get("/me", response_model=AuthUserResponse)
def get_me(user: CurrentUser = Depends(get_current_user)):
    with get_conn() as conn:
        profile = conn.execute(
            "SELECT display_name FROM public.user_profiles WHERE id = %s",
            (user.id,),
        ).fetchone()
    return AuthUserResponse(
        id=user.id,
        firebase_uid=user.firebase_uid,
        email=user.email,
        is_guest=user.is_guest,
        display_name=profile["display_name"] if profile else None,
    )