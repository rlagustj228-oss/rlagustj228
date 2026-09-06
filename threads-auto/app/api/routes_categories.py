"""카테고리 / 금칙어 / 프롬프트 관리."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, require_admin_csrf
from app.database import get_db
from app.models import AdminUser, BannedWord, Category, PromptTemplate
from app.schemas.common import (
    BannedWordCreate,
    BannedWordOut,
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    Message,
    PromptOut,
    PromptUpdate,
)

router = APIRouter(prefix="/api", tags=["config"])


# --------------------------------------------------------------------------- #
# 카테고리
# --------------------------------------------------------------------------- #
@router.get("/categories", response_model=list[CategoryOut])
def list_categories(
    db: Session = Depends(get_db), _: AdminUser = Depends(get_current_admin)
) -> list[CategoryOut]:
    rows = db.execute(select(Category).order_by(Category.id)).scalars().all()
    return [CategoryOut.model_validate(r) for r in rows]


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> CategoryOut:
    exists = db.execute(select(Category).where(Category.name == payload.name)).scalars().first()
    if exists:
        raise HTTPException(status_code=409, detail="같은 이름의 카테고리가 이미 있다.")
    cat = Category(**payload.model_dump())
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return CategoryOut.model_validate(cat)


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> CategoryOut:
    cat = db.get(Category, category_id)
    if cat is None:
        raise HTTPException(status_code=404, detail="카테고리를 찾을 수 없다.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(cat, key, value)
    db.commit()
    db.refresh(cat)
    return CategoryOut.model_validate(cat)


@router.delete("/categories/{category_id}", response_model=Message)
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    cat = db.get(Category, category_id)
    if cat is None:
        raise HTTPException(status_code=404, detail="카테고리를 찾을 수 없다.")
    name = cat.name
    # 연결된 콘텐츠는 category_id 가 NULL 로 남는다(기록 보존).
    db.delete(cat)
    db.commit()
    return Message(message=f"'{name}' 카테고리를 삭제했다.")


# --------------------------------------------------------------------------- #
# 금칙어
# --------------------------------------------------------------------------- #
@router.get("/banned-words", response_model=list[BannedWordOut])
def list_banned_words(
    db: Session = Depends(get_db), _: AdminUser = Depends(get_current_admin)
) -> list[BannedWordOut]:
    rows = db.execute(select(BannedWord).order_by(BannedWord.word)).scalars().all()
    return [BannedWordOut.model_validate(r) for r in rows]


@router.post("/banned-words", response_model=BannedWordOut, status_code=status.HTTP_201_CREATED)
def create_banned_word(
    payload: BannedWordCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> BannedWordOut:
    exists = db.execute(
        select(BannedWord).where(BannedWord.word == payload.word)
    ).scalars().first()
    if exists:
        raise HTTPException(status_code=409, detail="이미 등록된 금칙어다.")
    row = BannedWord(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return BannedWordOut.model_validate(row)


@router.delete("/banned-words/{word_id}", response_model=Message)
def delete_banned_word(
    word_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> Message:
    row = db.get(BannedWord, word_id)
    if row is None:
        raise HTTPException(status_code=404, detail="금칙어를 찾을 수 없다.")
    db.delete(row)
    db.commit()
    return Message(message="삭제했다.")


# --------------------------------------------------------------------------- #
# 프롬프트
# --------------------------------------------------------------------------- #
@router.get("/prompt", response_model=PromptOut)
def get_prompt(
    db: Session = Depends(get_db), _: AdminUser = Depends(get_current_admin)
) -> PromptOut:
    tpl = db.execute(
        select(PromptTemplate).where(PromptTemplate.name == "default")
    ).scalars().first()
    if tpl is None:
        raise HTTPException(status_code=404, detail="기본 프롬프트가 없다.")
    return PromptOut.model_validate(tpl)


@router.put("/prompt", response_model=PromptOut)
def update_prompt(
    payload: PromptUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> PromptOut:
    tpl = db.execute(
        select(PromptTemplate).where(PromptTemplate.name == "default")
    ).scalars().first()
    if tpl is None:
        tpl = PromptTemplate(name="default")
        db.add(tpl)
    # user_prompt 는 {category} 같은 자리표시자를 쓰므로 형식을 검증한다.
    required = ["{category}", "{format_name}", "{format_guide}"]
    missing = [r for r in required if r not in payload.user_prompt]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"user_prompt 에 다음 자리표시자가 있어야 한다: {', '.join(missing)}",
        )
    tpl.system_prompt = payload.system_prompt
    tpl.user_prompt = payload.user_prompt
    db.commit()
    db.refresh(tpl)
    return PromptOut.model_validate(tpl)


@router.post("/prompt/reset", response_model=PromptOut)
def reset_prompt(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_admin_csrf),
) -> PromptOut:
    from app.ai.prompts import DEFAULT_SYSTEM_PROMPT, DEFAULT_USER_PROMPT

    tpl = db.execute(
        select(PromptTemplate).where(PromptTemplate.name == "default")
    ).scalars().first()
    if tpl is None:
        tpl = PromptTemplate(name="default")
        db.add(tpl)
    tpl.system_prompt = DEFAULT_SYSTEM_PROMPT
    tpl.user_prompt = DEFAULT_USER_PROMPT
    db.commit()
    db.refresh(tpl)
    return PromptOut.model_validate(tpl)
