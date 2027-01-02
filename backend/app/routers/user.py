from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import sql
from psycopg.errors import ForeignKeyViolation

from ..auth import (
    CurrentUser,
    delete_firebase_user,
    get_current_user,
    get_current_user_strict,
)
from ..db import get_conn
from ..schemas import (
    DeleteAccountResponse,
    ShoppingListFromRecipeRequest,
    ShoppingListItemCreate,
    ShoppingListItemResponse,
    ShoppingListItemUpdate,
    ShoppingListSummaryResponse,
    UserProfileResponse,
    UserProfileUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["user"])

NON_NULLABLE_PROFILE_FIELDS = {
    "daily_budget_idr",
    "allergens",
    "cooking_tools",
    "region_slug",
}
NON_NULLABLE_SHOPPING_FIELDS = {
    "is_in_fridge",
    "is_checked_bought",
    "quantity",
    "estimated_cost_idr",
}


def _normalize_tags(values: list[str]) -> list[str]:
    seen: list[str] = []
    for raw in values:
        clean = raw.strip().lower()
        if clean and clean not in seen:
            seen.append(clean)
    return seen


def _build_shopping_summary(rows: list[dict]) -> dict:
    total_cost = 0
    remaining_cost = 0
    bought_count = 0
    for row in rows:
        cost = int(row["estimated_cost_idr"])
        is_bought = bool(row["is_checked_bought"])
        is_fridge = bool(row["is_in_fridge"])
        if not is_fridge:
            total_cost += cost
            if not is_bought:
                remaining_cost += cost
        if is_bought:
            bought_count += 1
    return {
        "items": rows,
        "total_items": len(rows),
        "bought_items": bought_count,
        "total_estimated_cost_idr": total_cost,
        "total_remaining_cost_idr": remaining_cost,
    }


@router.get("/profile", response_model=UserProfileResponse)
def get_profile(user: CurrentUser = Depends(get_current_user)):
    try:
        with get_conn() as conn:
            row = conn.execute(
                """
                SELECT id::text, display_name, daily_budget_idr, allergens,
                       cooking_tools, region_slug, updated_at::text
                FROM public.user_profiles
                WHERE id = %s
                """,
                (user.id,),
            ).fetchone()
            if row:
                return row

            conn.execute(
                """
                INSERT INTO public.user_profiles (id)
                VALUES (%s)
                ON CONFLICT (id) DO NOTHING
                """,
                (user.id,),
            )
            created = conn.execute(
                """
                SELECT id::text, display_name, daily_budget_idr, allergens,
                       cooking_tools, region_slug, updated_at::text
                FROM public.user_profiles
                WHERE id = %s
                """,
                (user.id,),
            ).fetchone()
            conn.commit()
            return created
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Gagal memuat profil: {e}")


@router.patch("/profile", response_model=UserProfileResponse)
def update_profile(
    payload: UserProfileUpdate,
    user: CurrentUser = Depends(get_current_user),
):
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=400, detail="Tidak ada field profil yang dikirim untuk diubah."
        )

    for key in NON_NULLABLE_PROFILE_FIELDS & updates.keys():
        if updates[key] is None:
            raise HTTPException(
                status_code=422, detail=f"Field '{key}' tidak boleh bernilai null."
            )

    if "display_name" in updates and updates["display_name"] is not None:
        cleaned = updates["display_name"].strip()
        if not cleaned:
            raise HTTPException(status_code=422, detail="display_name tidak boleh kosong.")
        updates["display_name"] = cleaned
    if "allergens" in updates:
        updates["allergens"] = _normalize_tags(updates["allergens"])
    if "cooking_tools" in updates:
        updates["cooking_tools"] = _normalize_tags(updates["cooking_tools"])
    if "region_slug" in updates:
        cleaned = updates["region_slug"].strip().lower()
        if not cleaned:
            raise HTTPException(status_code=422, detail="region_slug tidak boleh kosong.")
        updates["region_slug"] = cleaned

    updates["updated_at"] = datetime.now(timezone.utc)

    cols = list(updates.keys())
    insert_cols = sql.SQL(", ").join(
        [sql.Identifier("id"), *(sql.Identifier(c) for c in cols)]
    )
    insert_placeholders = sql.SQL(", ").join([sql.Placeholder()] * (len(cols) + 1))
    set_clause = sql.SQL(", ").join(
        sql.SQL("{} = EXCLUDED.{}").format(sql.Identifier(c), sql.Identifier(c))
        for c in cols
    )
    query = sql.SQL(
        """
        INSERT INTO public.user_profiles ({insert_cols})
        VALUES ({insert_placeholders})
        ON CONFLICT (id) DO UPDATE SET {set_clause}
        RETURNING id::text, display_name, daily_budget_idr, allergens,
                  cooking_tools, region_slug, updated_at::text
        """
    ).format(
        insert_cols=insert_cols,
        insert_placeholders=insert_placeholders,
        set_clause=set_clause,
    )
    params = [user.id, *(updates[c] for c in cols)]

    try:
        with get_conn() as conn:
            row = conn.execute(query, params).fetchone()
            conn.commit()
            return row
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Gagal memperbarui profil: {e}")


@router.get("/shopping-list", response_model=ShoppingListSummaryResponse)
def get_shopping_list(user: CurrentUser = Depends(get_current_user)):
    try:
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT id, recipe_title, commodity_id, display_name, quantity,
                       unit, estimated_cost_idr, is_in_fridge, is_checked_bought,
                       created_at::text
                FROM public.shopping_list_items
                WHERE user_id = %s
                ORDER BY created_at DESC
                """,
                (user.id,),
            ).fetchall()
        return _build_shopping_summary(rows)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Gagal memuat daftar belanja: {e}")


@router.post("/shopping-list", response_model=ShoppingListItemResponse, status_code=201)
def add_shopping_item(
    payload: ShoppingListItemCreate,
    user: CurrentUser = Depends(get_current_user),
):
    commodity_id = (
        payload.commodity_id.strip().lower() if payload.commodity_id else None
    )
    cost = 0 if payload.is_in_fridge else payload.estimated_cost_idr
    try:
        with get_conn() as conn:
            row = conn.execute(
                """
                INSERT INTO public.shopping_list_items (
                    user_id, recipe_title, commodity_id, display_name,
                    quantity, unit, estimated_cost_idr, is_in_fridge
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, recipe_title, commodity_id, display_name, quantity,
                          unit, estimated_cost_idr, is_in_fridge, is_checked_bought,
                          created_at::text
                """,
                (
                    user.id,
                    payload.recipe_title.strip(),
                    commodity_id,
                    payload.display_name.strip(),
                    payload.quantity,
                    payload.unit.strip().lower(),
                    cost,
                    payload.is_in_fridge,
                ),
            ).fetchone()
            conn.commit()
            return row
    except ForeignKeyViolation:
        raise HTTPException(
            status_code=400,
            detail=f"commodity_id '{commodity_id}' tidak ditemukan di katalog.",
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Gagal menambah item belanja: {e}")


@router.post(
    "/shopping-list/from-recipe",
    response_model=list[ShoppingListItemResponse],
    status_code=201,
)
def add_shopping_items_from_recipe(
    payload: ShoppingListFromRecipeRequest,
    user: CurrentUser = Depends(get_current_user),
):
    to_insert = [
        item
        for item in payload.items
        if payload.include_in_fridge or not item.is_in_fridge
    ]
    if not to_insert:
        raise HTTPException(
            status_code=400,
            detail="Semua bahan sudah ada di kulkas; tidak ada item untuk dibeli.",
        )

    inserted_rows = []
    try:
        with get_conn() as conn:
            for item in to_insert:
                commodity_id = (
                    item.commodity_id.strip().lower() if item.commodity_id else None
                )
                cost = 0 if item.is_in_fridge else item.estimated_cost_idr
                row = conn.execute(
                    """
                    INSERT INTO public.shopping_list_items (
                        user_id, recipe_title, commodity_id, display_name,
                        quantity, unit, estimated_cost_idr, is_in_fridge
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id, recipe_title, commodity_id, display_name, quantity,
                              unit, estimated_cost_idr, is_in_fridge, is_checked_bought,
                              created_at::text
                    """,
                    (
                        user.id,
                        payload.recipe_title.strip(),
                        commodity_id,
                        item.display_name.strip(),
                        item.quantity,
                        item.unit.strip().lower(),
                        cost,
                        item.is_in_fridge,
                    ),
                ).fetchone()
                inserted_rows.append(row)
            conn.commit()
        return inserted_rows
    except ForeignKeyViolation as e:
        raise HTTPException(
            status_code=400,
            detail=f"Ada commodity_id yang tidak ditemukan di katalog: {e}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=503, detail=f"Gagal menambahkan bahan resep: {e}"
        )


@router.patch(
    "/shopping-list/{item_id}", response_model=ShoppingListItemResponse
)
def update_shopping_item(
    item_id: UUID,
    payload: ShoppingListItemUpdate,
    user: CurrentUser = Depends(get_current_user),
):
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="Tidak ada perubahan yang dikirim.")

    for key in NON_NULLABLE_SHOPPING_FIELDS & updates.keys():
        if updates[key] is None:
            raise HTTPException(
                status_code=422, detail=f"Field '{key}' tidak boleh bernilai null."
            )

    cols = list(updates.keys())
    set_clause = sql.SQL(", ").join(
        sql.SQL("{} = %s").format(sql.Identifier(c)) for c in cols
    )
    query = sql.SQL(
        """
        UPDATE public.shopping_list_items
        SET {set_clause}
        WHERE id = %s AND user_id = %s
        RETURNING id, recipe_title, commodity_id, display_name, quantity,
                  unit, estimated_cost_idr, is_in_fridge, is_checked_bought,
                  created_at::text
        """
    ).format(set_clause=set_clause)
    params = [*(updates[c] for c in cols), item_id, user.id]

    try:
        with get_conn() as conn:
            row = conn.execute(query, params).fetchone()
            conn.commit()
        if not row:
            raise HTTPException(status_code=404, detail="Item belanja tidak ditemukan.")
        return row
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Gagal memperbarui item: {e}")


@router.delete("/shopping-list/{item_id}", status_code=204)
def delete_shopping_item(
    item_id: UUID,
    user: CurrentUser = Depends(get_current_user),
):
    try:
        with get_conn() as conn:
            deleted = conn.execute(
                """
                DELETE FROM public.shopping_list_items
                WHERE id = %s AND user_id = %s
                RETURNING id
                """,
                (item_id, user.id),
            ).fetchone()
            conn.commit()
        if not deleted:
            raise HTTPException(status_code=404, detail="Item belanja tidak ditemukan.")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Gagal menghapus item: {e}")


@router.delete("/shopping-list")
def clear_shopping_list(
    bought_only: bool = Query(default=True),
    user: CurrentUser = Depends(get_current_user),
):
    try:
        with get_conn() as conn:
            if bought_only:
                cur = conn.execute(
                    """
                    DELETE FROM public.shopping_list_items
                    WHERE user_id = %s AND is_checked_bought = TRUE
                    """,
                    (user.id,),
                )
            else:
                cur = conn.execute(
                    "DELETE FROM public.shopping_list_items WHERE user_id = %s",
                    (user.id,),
                )
            deleted_count = cur.rowcount
            conn.commit()
        return {"deleted_count": deleted_count}
    except Exception as e:
        raise HTTPException(
            status_code=503, detail=f"Gagal membersihkan daftar belanja: {e}"
        )


@router.delete("/account", response_model=DeleteAccountResponse)
def delete_account(user: CurrentUser = Depends(get_current_user_strict)):
    """Hapus permanen akun di Firebase Auth lalu di Neon (ON DELETE CASCADE)."""
    try:
        delete_firebase_user(user.firebase_uid)
    except Exception as e:
        raise HTTPException(
            status_code=502, detail=f"Gagal menghapus akun di Firebase Auth: {e}"
        )

    try:
        with get_conn() as conn:
            conn.execute("DELETE FROM public.users WHERE id = %s", (user.id,))
            conn.commit()
        return {
            "deleted": True,
            "message": "Akun dan data pribadi terkait telah dihapus permanen.",
        }
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Akun Firebase terhapus, tetapi gagal membersihkan database: {e}",
        )