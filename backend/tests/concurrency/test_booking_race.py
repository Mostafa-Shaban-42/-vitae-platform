# backend/tests/concurrency/test_booking_race.py
"""Concurrency proof: 100 parallel booking requests for the exact same slot -> 1 winner, 99 SlotUnavailable."""
import asyncio
from datetime import UTC, date, datetime, time, timedelta
import uuid

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.errors import SlotUnavailableError
from app.core.security import hash_password
from app.db.enums import AppointmentSource, AppointmentStatus
from app.db.models import (
    Branch,
    BranchSpecialty,
    Doctor,
    DoctorSchedule,
    Organization,
    Patient,
    Specialty,
    User,
)
from app.modules.appointments.booking_engine import book_appointment


@pytest.mark.asyncio
async def test_hundred_parallel_bookings_single_winner():
    settings = get_settings()
    engine = create_async_engine(str(settings.database_url))
    factory = async_sessionmaker(engine, expire_on_commit=False)

    # Seed isolated test fixtures
    async with factory() as setup_sess:
        async with setup_sess.begin():
            org = Organization(name="Race Test Clinic", slug=f"race-{uuid.uuid4().hex[:6]}")
            setup_sess.add(org)
            await setup_sess.flush()

            branch = Branch(organization_id=org.id, code="B1", name="Main", timezone="UTC")
            spec = Specialty(organization_id=org.id, code="GEN", name_en="General")
            setup_sess.add_all([branch, spec])
            await setup_sess.flush()

            setup_sess.add(BranchSpecialty(organization_id=org.id, branch_id=branch.id, specialty_id=spec.id))

            doc_user = User(
                organization_id=org.id,
                email=f"doc-{uuid.uuid4().hex[:6]}@test.local",
                password_hash=hash_password("Secret123!"),
                full_name="Dr. Concurrency",
            )
            setup_sess.add(doc_user)
            await setup_sess.flush()

            doctor = Doctor(
                organization_id=org.id,
                user_id=doc_user.id,
                branch_id=branch.id,
                specialty_id=spec.id,
                license_number=f"LIC-{uuid.uuid4().hex[:6]}",
                default_slot_minutes=30,
            )
            setup_sess.add(doctor)
            await setup_sess.flush()

            tomorrow = date.today() + timedelta(days=1)
            setup_sess.add(
                DoctorSchedule(
                    organization_id=org.id,
                    doctor_id=doctor.id,
                    day_of_week=tomorrow.weekday(),
                    start_time=time(9, 0),
                    end_time=time(12, 0),
                    slot_minutes=30,
                    valid_from=tomorrow,
                )
            )

            patients: list[Patient] = []
            for idx in range(25):
                p = Patient(
                    organization_id=org.id,
                    mrn=f"MRN-{uuid.uuid4().hex[:6]}",
                    first_name=f"Patient{idx}",
                    last_name="Test",
                    date_of_birth=date(1990, 1, 1),
                )
                setup_sess.add(p)
                patients.append(p)
            await setup_sess.flush()

            org_id, doctor_id = org.id, doctor.id
            patient_ids = [p.id for p in patients]
            slot_start = datetime.combine(tomorrow, time(10, 0), tzinfo=UTC)
            slot_end = slot_start + timedelta(minutes=30)

    async def _attempt_book(pid: uuid.UUID) -> str:
        async with factory() as s:
            async with s.begin():
                try:
                    await book_appointment(
                        s,
                        organization_id=org_id,
                        doctor_id=doctor_id,
                        patient_id=pid,
                        start_at=slot_start,
                        end_at=slot_end,
                        source=AppointmentSource.WEB,
                        initial_status=AppointmentStatus.CONFIRMED,
                        is_patient_actor=False,
                    )
                    return "WON"
                except SlotUnavailableError:
                    return "LOST"

    tasks = [_attempt_book(patient_ids[i % len(patient_ids)]) for i in range(100)]
    results = await asyncio.gather(*tasks)

    assert results.count("WON") == 1
    assert results.count("LOST") == 99
    await engine.dispose()