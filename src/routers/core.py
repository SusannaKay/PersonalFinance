"""Health check, app settings, category CRUD, and tag listing endpoints."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, HTTPException

from db import (
    create_category,
    delete_category as delete_category_entry,
    get_app_settings,
    get_categories,
    get_connection,
    reload_categories_from_db,
    update_app_settings,
    update_category_label,
)
from ..schemas import (
    AppSettingsMutation,
    AppSettingsResponse,
    CategoryInfo,
    CategoryMutationRequest,
    TagInfo,
)

router = APIRouter()


@router.get("/health")
def health_check() -> dict[str, str]:
    """Simple endpoint for uptime monitoring."""
    return {"status": "ok"}


@router.get("/settings", response_model=AppSettingsResponse)
def read_app_settings() -> AppSettingsResponse:
    return AppSettingsResponse(**get_app_settings())


@router.put("/settings", response_model=AppSettingsResponse)
def put_app_settings(payload: AppSettingsMutation) -> AppSettingsResponse:
    try:
        settings = update_app_settings(payday_day=payload.payday_day)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return AppSettingsResponse(**settings)


@router.get("/categories", response_model=List[CategoryInfo])
def list_categories() -> List[CategoryInfo]:
    return [
        CategoryInfo(id=cat_id, label=label)
        for cat_id, label in sorted(get_categories().items(), key=lambda item: item[1])
    ]


@router.post("/categories", response_model=CategoryInfo)
def create_category_api(request: CategoryMutationRequest) -> CategoryInfo:
    try:
        created = create_category(request.label)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    reload_categories_from_db()
    return CategoryInfo(id=created["id"], label=created["label"])


@router.put("/categories/{category_id}", response_model=CategoryInfo)
def update_category_api(category_id: str, request: CategoryMutationRequest) -> CategoryInfo:
    try:
        updated = update_category_label(category_id, request.label)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    reload_categories_from_db()
    return CategoryInfo(id=updated["id"], label=updated["label"])


@router.delete("/categories/{category_id}")
def delete_category_api(category_id: str) -> dict[str, object]:
    try:
        delete_category_entry(category_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    reload_categories_from_db()
    return {"category_id": category_id, "deleted": True}


@router.get("/tags", response_model=List[TagInfo])
def list_tags() -> List[TagInfo]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT tg.name, COUNT(tt.transaction_id) as usage_count
            FROM tags AS tg
            LEFT JOIN transaction_tags AS tt ON tt.tag_id = tg.id
            WHERE tg.archived = 0
            GROUP BY tg.id, tg.name
            ORDER BY tg.name COLLATE NOCASE
            """
        )
        return [
            TagInfo(name=row[0], usage_count=int(row[1] or 0))
            for row in cur.fetchall()
        ]
    finally:
        conn.close()

