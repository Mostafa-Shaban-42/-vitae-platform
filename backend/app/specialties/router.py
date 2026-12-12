from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional

router = APIRouter(prefix="/api/specialties", tags=["specialties"])

# Single Source of Truth للتخصصات
# الأدمن يضيف / يخفي من هنا، والـ Frontend كله بيقرا من هنا
SPECIALTIES = [
    {"id": 1, "name": "Cardiology", "icon": "Heart", "description": "Heart & cardiovascular care", "is_active": True},
    {"id": 2, "name": "Dermatology", "icon": "Sparkles", "description": "Skin, hair & nails", "is_active": True},
    {"id": 3, "name": "Orthopedics", "icon": "Bone", "description": "Bones, joints & muscles", "is_active": True},
    {"id": 4, "name": "Neurology", "icon": "Brain", "description": "Brain & nerves", "is_active": True},
    {"id": 5, "name": "Pediatrics", "icon": "Baby", "description": "Children's health", "is_active": True},
    {"id": 6, "name": "Internal Medicine", "icon": "Stethoscope", "description": "General & internal care", "is_active": True},
    {"id": 7, "name": "ENT", "icon": "Ear", "description": "Ear, nose & throat", "is_active": True},
    {"id": 8, "name": "Ophthalmology", "icon": "Eye", "description": "Eyes & vision", "is_active": True},
    {"id": 9, "name": "Psychiatry", "icon": "MessageCircle", "description": "Mental health", "is_active": True},
    {"id": 10, "name": "Gynecology", "icon": "HeartHandshake", "description": "Women's health", "is_active": True},
]

class SpecialtyCreate(BaseModel):
    name: str
    icon: Optional[str] = "Stethoscope"
    description: Optional[str] = ""

class SpecialtyUpdate(BaseModel):
    name: Optional[str] = None
    icon: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None

def _next_id():
    return max([s["id"] for s in SPECIALTIES], default=0) + 1

@router.get("")
def list_specialties(include_inactive: bool = False):
    # للمريض والحجز: بيرجع النشط بس
    # للأدمن: لو include_inactive=True بيرجع الكل
    if include_inactive:
        return SPECIALTIES
    return [s for s in SPECIALTIES if s.get("is_active", True)]

@router.get("/{specialty_id}")
def get_specialty(specialty_id: int):
    for s in SPECIALTIES:
        if s["id"] == specialty_id:
            return s
    raise HTTPException(status_code=404, detail="Specialty not found")

@router.post("")
def add_specialty(data: SpecialtyCreate):
    # الأدمن يضيف تخصص جديد -> يظهر فوراً في Home + Doctors + Booking
    for s in SPECIALTIES:
        if s["name"].lower() == data.name.strip().lower():
            raise HTTPException(status_code=400, detail="Specialty already exists")
    new_item = {
        "id": _next_id(),
        "name": data.name.strip(),
        "icon": data.icon or "Stethoscope",
        "description": data.description or "",
        "is_active": True,
    }
    SPECIALTIES.append(new_item)
    return new_item

@router.put("/{specialty_id}")
def update_specialty(specialty_id: int, data: SpecialtyUpdate):
    for s in SPECIALTIES:
        if s["id"] == specialty_id:
            if data.name is not None:
                s["name"] = data.name.strip()
            if data.icon is not None:
                s["icon"] = data.icon
            if data.description is not None:
                s["description"] = data.description
            if data.is_active is not None:
                s["is_active"] = data.is_active
            return s
    raise HTTPException(status_code=404, detail="Specialty not found")

@router.delete("/{specialty_id}")
def delete_specialty(specialty_id: int):
    # مسح = إخفاء، مش مسح نهائي، عشان الدكاترة القدام ميتكسرش
    for s in SPECIALTIES:
        if s["id"] == specialty_id:
            s["is_active"] = False
            return {"ok": True, "message": f"{s['name']} hidden, will disappear from Booking"}
    raise HTTPException(status_code=404, detail="Specialty not found")