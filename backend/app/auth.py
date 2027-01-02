import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path

import firebase_admin
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials
from psycopg.errors import UniqueViolation

from .db import get_conn

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=BACKEND_DIR / ".env")

_bearer = HTTPBearer(auto_error=False)
_init_lock = threading.Lock()


@dataclass(frozen=True)
class CurrentUser:
    id: str  # UUID internal di public.users.id
    firebase_uid: str  # UID eksternal dari Firebase Auth
    email: str | None
    is_guest: bool


def _ensure_firebase_app() -> None:
    if firebase_admin._apps:
        return
    with _init_lock:
        if firebase_admin._apps:
            return

        raw_json = os.getenv("FIREBASE_CREDENTIALS_JSON", "").strip()
        if raw_json:
            cred = credentials.Certificate(json.loads(raw_json))
            firebase_admin.initialize_app(cred)
            return

        raw_path = os.getenv("FIREBASE_CREDENTIALS_PATH", "").strip()
        if not raw_path:
            raise RuntimeError(
                "FIREBASE_CREDENTIALS_PATH atau FIREBASE_CREDENTIALS_JSON "
                f"belum diisi di {BACKEND_DIR / '.env'}"
            )
        cred_path = Path(raw_path)
        if not cred_path.is_absolute():
            cred_path = (BACKEND_DIR / cred_path).resolve()
        if not cred_path.is_file():
            raise FileNotFoundError(
                f"File service account Firebase tidak ditemukan: {cred_path}"
            )
        cred = credentials.Certificate(str(cred_path))
        firebase_admin.initialize_app(cred)


def _verify_token(token: str, check_revoked: bool = False) -> dict | None:
    _ensure_firebase_app()
    try:
        return firebase_auth.verify_id_token(token, check_revoked=check_revoked)
    except (
        firebase_auth.InvalidIdTokenError,
        firebase_auth.UserDisabledError,
        firebase_auth.UserNotFoundError,
        ValueError,
    ):
        return None
    except firebase_auth.CertificateFetchError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Gagal mengambil sertifikat verifikasi Firebase: {e}",
        )


def _sync_user_in_db(decoded: dict) -> CurrentUser:
    firebase_uid = str(decoded.get("uid") or "").strip()
    if not firebase_uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token Firebase tidak memuat UID yang valid.",
        )

    email = (decoded.get("email") or "").strip().lower() or None
    provider = (decoded.get("firebase") or {}).get("sign_in_provider")
    is_guest = provider == "anonymous"
    default_name = (decoded.get("name") or "").strip() or (
        "Tamu" if is_guest else "Anak Kos"
    )

    try:
        with get_conn() as conn:
            existing = conn.execute(
                """
                SELECT id::text, email, is_guest
                FROM public.users
                WHERE firebase_uid = %s
                """,
                (firebase_uid,),
            ).fetchone()

            if existing:
                uid = existing["id"]
                if existing["email"] != email or existing["is_guest"] != is_guest:
                    conn.execute(
                        """
                        UPDATE public.users
                        SET email = %s, is_guest = %s
                        WHERE id = %s
                        """,
                        (email, is_guest, uid),
                    )
                    conn.commit()
                return CurrentUser(
                    id=uid,
                    firebase_uid=firebase_uid,
                    email=email,
                    is_guest=is_guest,
                )

            inserted = conn.execute(
                """
                INSERT INTO public.users (firebase_uid, email, is_guest)
                VALUES (%s, %s, %s)
                ON CONFLICT (firebase_uid) DO NOTHING
                RETURNING id::text
                """,
                (firebase_uid, email, is_guest),
            ).fetchone()

            if inserted:
                uid = inserted["id"]
                conn.execute(
                    """
                    INSERT INTO public.user_profiles (id, display_name)
                    VALUES (%s, %s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (uid, default_name),
                )
            else:
                row = conn.execute(
                    "SELECT id::text FROM public.users WHERE firebase_uid = %s",
                    (firebase_uid,),
                ).fetchone()
                uid = row["id"]

            conn.commit()
            return CurrentUser(
                id=uid,
                firebase_uid=firebase_uid,
                email=email,
                is_guest=is_guest,
            )
    except UniqueViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email ini sudah terhubung dengan akun lain.",
        )


def delete_firebase_user(firebase_uid: str) -> None:
    _ensure_firebase_app()
    try:
        firebase_auth.delete_user(firebase_uid)
    except firebase_auth.UserNotFoundError:
        pass


def get_optional_user_id(
    credentials_obj: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str | None:
    if credentials_obj is None or credentials_obj.scheme.lower() != "bearer":
        return None
    token = credentials_obj.credentials.strip()
    if not token:
        return None
    decoded = _verify_token(token, check_revoked=False)
    if not decoded:
        return None
    return _sync_user_in_db(decoded).id


def get_current_user(
    credentials_obj: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    if credentials_obj is None or credentials_obj.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header Authorization: Bearer <firebase_id_token> wajib dikirim.",
        )
    token = credentials_obj.credentials.strip()
    decoded = _verify_token(token, check_revoked=False) if token else None
    if not decoded:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token Firebase tidak valid atau sudah kedaluwarsa.",
        )
    return _sync_user_in_db(decoded)


def get_current_user_strict(
    credentials_obj: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    if credentials_obj is None or credentials_obj.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header Authorization: Bearer <firebase_id_token> wajib dikirim.",
        )
    token = credentials_obj.credentials.strip()
    decoded = _verify_token(token, check_revoked=True) if token else None
    if not decoded:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token Firebase tidak valid, dicabut, atau sudah kedaluwarsa.",
        )
    return _sync_user_in_db(decoded)