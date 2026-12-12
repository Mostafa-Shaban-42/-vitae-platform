from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Boolean
from sqlalchemy.dialects.postgresql import UUID
import uuid
from app.db.base import Base

# جدول مواعيد عمل الدكتور - ده اللي النظم العالمية كلها بتعمله
class DoctorWorkingHours(Base):
    __tablename__ = "doctor_working_hours"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doctor_id = Column(UUID(as_uuid=True), ForeignKey("doctors.id"), nullable=False, index=True)
    organization_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    weekday = Column(Integer, nullable=False)  # 0=Sunday, 6=Saturday
    start_time = Column(String, nullable=False)  # "09:00"
    end_time = Column(String, nullable=False)    # "12:00"
    is_active = Column(Boolean, default=True)

# جدول قفل معاد معين - Block
class DoctorBlock(Base):
    __tablename__ = "doctor_blocks"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doctor_id = Column(UUID(as_uuid=True), ForeignKey("doctors.id"), nullable=False, index=True)
    organization_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    block_date = Column(String, nullable=False)  # "2026-12-14"
    block_time = Column(String, nullable=False)  # "09:00"
    reason = Column(String, default="Blocked by admin")