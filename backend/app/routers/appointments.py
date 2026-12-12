@router.get("/v1/appointments")
def list_appointments(
    doctor_id: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    # ===== ده اللي كان بايظ: كان بيقرا من Seed، مش من الجدول الحقيقي =====
    # الصح: اقرا من نفس جدول الحجوزات اللي POST /public/book بيكتب فيه
    query = db.query(Appointment).filter(Appointment.organization_id == uuid.UUID(user.get("org")))
    if doctor_id:
        query = query.filter(Appointment.doctor_id == doctor_id)
    if status:
        query = query.filter(Appointment.status == status)
    if date_from:
        query = query.filter(Appointment.start_at >= date_from)
    if date_to:
        query = query.filter(Appointment.start_at <= date_to)
    # رتب من الأجدد للأقدم، عشان الحجز الجديد يظهر أول واحد
    rows = query.order_by(Appointment.created_at.desc()).offset(offset).limit(limit).all()
    return rows

# ===== وبدّل دالة slots دي =====
@router.get("/v1/appointments/public/slots")
def public_slots(doctor_id: str, target_date: str, db: Session = Depends(get_db)):
    # ولّد المواعيد من مواعيد العمل، مش من مواعيد ثابتة
    from app.routers.doctor_schedule import generate_slots_for_doctor
    return {"slots": generate_slots_for_doctor(db, doctor_id, target_date)}