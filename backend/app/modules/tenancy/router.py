import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import CurrentPrincipal, require_permissions
from app.core.errors import PermissionDeniedError
from app.db.models import Branch, BranchSpecialty, Specialty
from app.db.session import get_db_session, get_uow

router = APIRouter(prefix="/tenancy", tags=["Tenancy & Branches"])


class CreateBranchRequest(BaseModel):
    code: str
    name: str
    address_line: str | None = None
    city: str | None = None
    phone: str | None = None
    email: str | None = None
    timezone: str = "Africa/Cairo"


class CreateSpecialtyRequest(BaseModel):
    code: str
    name_en: str
    name_ar: str | None = None
    description: str | None = None


class UpdateBranchRequest(BaseModel):
    model_config = {"extra": "forbid"}
    name: str | None = None
    address_line: str | None = None
    city: str | None = None
    phone: str | None = None
    email: str | None = None
    timezone: str | None = None
    is_active: bool | None = None


class UpdateSpecialtyRequest(BaseModel):
    model_config = {"extra": "forbid"}
    name_en: str | None = None
    name_ar: str | None = None
    description: str | None = None
    is_active: bool | None = None


@router.get("/branches")
async def list_branches(
    principal: CurrentPrincipal = Depends(require_permissions("schedule:read")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    rows = (
        await session.execute(
            select(Branch).where(
                Branch.organization_id == principal.organization_id,
                Branch.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    return [{"id": str(b.id), "code": b.code, "name": b.name, "city": b.city, "timezone": b.timezone} for b in rows]


@router.get("/specialties")
async def list_specialties(
    principal: CurrentPrincipal = Depends(require_permissions("schedule:read")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    rows = (
        await session.execute(
            select(Specialty).where(
                Specialty.organization_id == principal.organization_id,
                Specialty.is_active.is_(True),
            )
        )
    ).scalars().all()
    return [{"id": str(item.id), "code": item.code, "name_en": item.name_en, "name_ar": item.name_ar} for item in rows]


@router.get("/specialties/public")
async def list_public_specialties():
    organization_id = get_settings().public_organization_id
    if organization_id is None:
        raise HTTPException(status_code=503, detail="Public clinic directory is not configured.")
    async with get_uow(org_id=organization_id) as session:
        rows = (
            await session.execute(
                select(Specialty).where(
                    Specialty.organization_id == organization_id,
                    Specialty.is_active.is_(True),
                )
            )
        ).scalars().all()
    return [{"id": str(item.id), "code": item.code, "name_en": item.name_en, "name_ar": item.name_ar} for item in rows]


@router.get("/branches/public")
async def list_public_branches():
    organization_id = get_settings().public_organization_id
    if organization_id is None:
        raise HTTPException(status_code=503, detail="Public clinic directory is not configured.")
    async with get_uow(org_id=organization_id) as session:
        rows = (
            await session.execute(
                select(Branch).where(
                    Branch.organization_id == organization_id,
                    Branch.deleted_at.is_(None),
                    Branch.is_active.is_(True),
                )
            )
        ).scalars().all()
    return [
        {
            "id": str(branch.id),
            "code": branch.code,
            "name": branch.name,
            "city": branch.city,
            "timezone": branch.timezone,
        }
        for branch in rows
    ]


@router.post("/branches", status_code=status.HTTP_201_CREATED)
async def create_branch(
    body: CreateBranchRequest,
    principal: CurrentPrincipal = Depends(require_permissions("branch:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    branch = Branch(
        organization_id=principal.organization_id,
        code=body.code.upper(),
        name=body.name,
        address_line=body.address_line,
        city=body.city,
        phone=body.phone,
        email=body.email,
        timezone=body.timezone,
    )
    session.add(branch)
    await session.flush()
    return {"id": str(branch.id), "code": branch.code, "name": branch.name}


@router.post("/specialties", status_code=status.HTTP_201_CREATED)
async def create_specialty(
    body: CreateSpecialtyRequest,
    principal: CurrentPrincipal = Depends(require_permissions("specialty:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    spec = Specialty(
        organization_id=principal.organization_id,
        code=body.code.upper(),
        name_en=body.name_en,
        name_ar=body.name_ar,
        description=body.description,
    )
    session.add(spec)
    await session.flush()
    return {"id": str(spec.id), "code": spec.code, "name_en": spec.name_en, "name_ar": spec.name_ar}


@router.post("/branches/{branch_id}/specialties/{specialty_id}", status_code=status.HTTP_204_NO_CONTENT)
async def link_branch_specialty(
    branch_id: uuid.UUID,
    specialty_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_permissions("branch:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    await session.execute(
        pg_insert(BranchSpecialty)
        .values(organization_id=principal.organization_id, branch_id=branch_id, specialty_id=specialty_id)
        .on_conflict_do_nothing()
    )


@router.patch("/branches/{branch_id}")
async def update_branch(
    branch_id: uuid.UUID,
    body: UpdateBranchRequest,
    principal: CurrentPrincipal = Depends(require_permissions("branch:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    branch = (await session.execute(select(Branch).where(Branch.organization_id == principal.organization_id, Branch.id == branch_id).with_for_update())).scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Branch not found.")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(branch, field, value)
    await session.flush()
    return {"id": str(branch.id), "code": branch.code, "name": branch.name, "is_active": branch.is_active}


@router.patch("/specialties/{specialty_id}")
async def update_specialty(
    specialty_id: uuid.UUID,
    body: UpdateSpecialtyRequest,
    principal: CurrentPrincipal = Depends(require_permissions("specialty:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    specialty = (await session.execute(select(Specialty).where(Specialty.organization_id == principal.organization_id, Specialty.id == specialty_id).with_for_update())).scalar_one_or_none()
    if specialty is None:
        raise HTTPException(status_code=404, detail="Specialty not found.")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(specialty, field, value)
    await session.flush()
    return {"id": str(specialty.id), "code": specialty.code, "name_en": specialty.name_en, "name_ar": specialty.name_ar, "is_active": specialty.is_active}