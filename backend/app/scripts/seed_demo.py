"""Seed a production-shaped VITA demo dataset for local development."""
import asyncio
import secrets
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.enums import AppointmentSource, AppointmentStatus, Gender, VisitType
from app.db.models import Appointment, Branch, BranchSpecialty, Doctor, DoctorSchedule, Organization, Patient, Specialty, User
from app.db.session import get_uow


async def main() -> None:
    settings = get_settings()
    async with get_uow(bypass_rls=True) as session:
        org = None
        if settings.public_organization_id is not None:
            org = (await session.execute(select(Organization).where(Organization.id == settings.public_organization_id))).scalar_one_or_none()
        if org is None:
            org = (await session.execute(select(Organization).where(Organization.slug == "vita-egypt"))).scalar_one_or_none()
        if org is None:
            org = Organization(name="VITA", legal_name="VITA Healthcare", slug="vita-egypt", default_timezone="Africa/Cairo", currency="EGP", default_locale="ar")
            session.add(org)
            await session.flush()

        branches = []
        for code, name, city in (("DEMO-ZAMALEK", "Zamalek", "Cairo"), ("DEMO-CAIRO", "Cairo", "Cairo")):
            row = (await session.execute(select(Branch).where(Branch.organization_id == org.id, Branch.code == code))).scalar_one_or_none()
            if row is None:
                row = Branch(organization_id=org.id, code=code, name=name, city=city, timezone="Africa/Cairo")
                session.add(row)
                await session.flush()
            else:
                row.name = name
                row.city = city
                row.is_active = True
            branches.append(row)

        specialties_data = [
            ("CARDIO", "Cardiology", "قلب"),
            ("ORTHO", "Orthopedics", "عظام"),
            ("INTERNAL", "Internal Medicine", "باطنة"),
            ("PEDIATRICS", "Pediatrics", "أطفال"),
            ("DERMA", "Dermatology", "جلدية"),
            ("OBGYN", "OB-GYN", "نساء وتوليد"),
            ("DENTAL", "Dentistry", "أسنان"),
            ("OPHTHALMOLOGY", "Ophthalmology", "عيون"),
            ("NEUROLOGY", "Neurology", "مخ وأعصاب"),
            ("ENT", "ENT", "أنف وأذن وحنجرة"),
        ]
        specialties = []
        for code, name_en, name_ar in specialties_data:
            row = (await session.execute(select(Specialty).where(Specialty.organization_id == org.id, Specialty.code == code))).scalar_one_or_none()
            if row is None:
                row = Specialty(organization_id=org.id, code=code, name_en=name_en, name_ar=name_ar)
                session.add(row)
                await session.flush()
            else:
                row.name_en = name_en
                row.name_ar = name_ar
                row.is_active = True
            specialties.append(row)

        for branch in branches:
            for specialty in specialties:
                association = await session.get(BranchSpecialty, (branch.id, specialty.id))
                if association is None:
                    session.add(BranchSpecialty(organization_id=org.id, branch_id=branch.id, specialty_id=specialty.id))

        doctor_data = [
            ("Dr. Ahmed Hassan", "CARDIO", "male", 600, 4.8, 126, ["Allianz", "AXA"], "Demo cardiology profile for local testing; credentials and reviews are not verified."),
            ("Dr. Salma El-Sayed", "CARDIO", "female", 650, 4.9, 94, ["MetLife", "AXA"], "Demo cardiology profile for local testing; credentials and reviews are not verified."),
            ("Dr. Yasser Amin", "CARDIO", "male", 700, 4.7, 81, ["Allianz", "MetLife"], "Demo cardiology profile for local testing; credentials and reviews are not verified."),
            ("Dr. Mona Khalil", "ORTHO", "female", 550, 4.8, 113, ["Allianz", "AXA"], "Demo orthopedics profile for local testing; credentials and reviews are not verified."),
            ("Dr. Omar Farouk", "ORTHO", "male", 600, 4.6, 76, ["MetLife"], "Demo orthopedics profile for local testing; credentials and reviews are not verified."),
            ("Dr. Rami Fouad", "ORTHO", "male", 700, 4.9, 88, ["Allianz", "MetLife"], "Demo orthopedics profile for local testing; credentials and reviews are not verified."),
            ("Dr. Karim Adel", "INTERNAL", "male", 450, 4.7, 139, ["AXA", "MetLife"], "Demo internal medicine profile for local testing; credentials and reviews are not verified."),
            ("Dr. Nour El-Din", "INTERNAL", "female", 500, 4.8, 101, ["Allianz", "AXA"], "Demo internal medicine profile for local testing; credentials and reviews are not verified."),
            ("Dr. Dina Saeed", "INTERNAL", "female", 550, 4.6, 67, ["MetLife"], "Demo internal medicine profile for local testing; credentials and reviews are not verified."),
            ("Dr. Laila Mansour", "PEDIATRICS", "female", 500, 4.9, 182, ["Allianz", "MetLife"], "Demo pediatrics profile for local testing; credentials and reviews are not verified."),
            ("Dr. Youssef Samir", "PEDIATRICS", "male", 550, 4.7, 96, ["AXA"], "Demo pediatrics profile for local testing; credentials and reviews are not verified."),
            ("Dr. Amr Hany", "PEDIATRICS", "male", 600, 4.8, 73, ["Allianz", "AXA"], "Demo pediatrics profile for local testing; credentials and reviews are not verified."),
            ("Dr. Hala Ibrahim", "DERMA", "female", 500, 4.9, 154, ["Allianz", "AXA", "MetLife"], "Demo dermatology profile for local testing; credentials and reviews are not verified."),
            ("Dr. Tarek Nabil", "DERMA", "male", 600, 4.5, 58, ["MetLife"], "Demo dermatology profile for local testing; credentials and reviews are not verified."),
            ("Dr. Sara Mahmoud", "OBGYN", "female", 700, 4.9, 167, ["Allianz", "MetLife"], "Demo OB-GYN profile for local testing; credentials and reviews are not verified."),
            ("Dr. Aya Hassan", "OBGYN", "female", 750, 4.8, 121, ["AXA", "MetLife"], "Demo OB-GYN profile for local testing; credentials and reviews are not verified."),
            ("Dr. Mostafa Ali", "DENTAL", "male", 400, 4.7, 109, ["Allianz", "AXA"], "Demo dentistry profile for local testing; credentials and reviews are not verified."),
            ("Dr. Farah Adel", "DENTAL", "female", 450, 4.9, 143, ["MetLife", "AXA"], "Demo dentistry profile for local testing; credentials and reviews are not verified."),
            ("Dr. Hossam El-Shenawy", "OPHTHALMOLOGY", "male", 600, 4.8, 92, ["Allianz", "MetLife"], "Demo ophthalmology profile for local testing; credentials and reviews are not verified."),
            ("Dr. Dina Kamal", "OPHTHALMOLOGY", "female", 650, 4.7, 86, ["AXA"], "Demo ophthalmology profile for local testing; credentials and reviews are not verified."),
            ("Dr. Mahmoud El-Safty", "NEUROLOGY", "male", 750, 4.9, 77, ["Allianz", "AXA"], "Demo neurology profile for local testing; credentials and reviews are not verified."),
            ("Dr. Rania Fathy", "NEUROLOGY", "female", 800, 4.8, 69, ["MetLife", "AXA"], "Demo neurology profile for local testing; credentials and reviews are not verified."),
            ("Dr. Khaled Mostafa", "ENT", "male", 500, 4.6, 84, ["Allianz"], "Demo ENT profile for local testing; credentials and reviews are not verified."),
            ("Dr. Mariam Adel", "ENT", "female", 550, 4.9, 132, ["Allianz", "MetLife"], "Demo ENT profile for local testing; credentials and reviews are not verified."),
        ]
        doctor_names = {row[0] for row in doctor_data}
        earlier_demo_users = (await session.execute(select(User).where(User.email.like("demo-doctor-%@vita.eg")))).scalars().all()
        for old_user in earlier_demo_users:
            old_doctor = (await session.execute(select(Doctor).where(Doctor.organization_id == old_user.organization_id, Doctor.user_id == old_user.id))).scalar_one_or_none()
            if old_doctor is not None:
                old_doctor.is_active = False
        for old_user in (await session.execute(select(User).where(User.organization_id == org.id, User.email.like("doctor%@vita.eg")))).scalars():
            if old_user.full_name not in doctor_names:
                old_doctor = (await session.execute(select(Doctor).where(Doctor.organization_id == org.id, Doctor.user_id == old_user.id))).scalar_one_or_none()
                if old_doctor is not None:
                    old_doctor.is_active = False

        doctors = []
        specialty_by_code = {specialty.code: specialty for specialty in specialties}
        for i, (name, specialty_code, gender, fee, rating, review_count, insurance_companies, bio) in enumerate(doctor_data, start=1):
            email = f"demo-{org.slug}-doctor-{i:02d}@vita.eg"
            user = (await session.execute(select(User).where(User.organization_id == org.id, User.email == email))).scalar_one_or_none()
            if user is None:
                user = User(organization_id=org.id, email=email, password_hash="$argon2id$demo-not-for-login", full_name=name, is_active=False)
                session.add(user)
                await session.flush()
            user.full_name = name
            doctor = (await session.execute(select(Doctor).where(Doctor.organization_id == org.id, Doctor.user_id == user.id))).scalar_one_or_none()
            if doctor is None:
                doctor = Doctor(organization_id=org.id, user_id=user.id, branch_id=branches[(i - 1) % 2].id, specialty_id=specialty_by_code[specialty_code].id,
                               license_number=f"EG-DEMO-LIC-{i:04d}", title="Specialist", bio=bio, gender=gender, rating=rating, review_count=review_count,
                               education=[f"Demo qualification in {specialty_by_code[specialty_code].name_en}"], experience_years=5 + (i % 16),
                               insurance_companies=insurance_companies, languages=["ar", "en"], consultation_fee=fee, follow_up_fee=fee // 2, default_slot_minutes=20)
                session.add(doctor)
                await session.flush()
            else:
                doctor.branch_id = branches[(i - 1) % 2].id
                doctor.specialty_id = specialty_by_code[specialty_code].id
                doctor.license_number = f"EG-DEMO-LIC-{i:04d}"
                doctor.title = "Specialist"
                doctor.bio = bio
                doctor.education = [f"Demo qualification in {specialty_by_code[specialty_code].name_en}"]
                doctor.experience_years = 5 + (i % 16)
                doctor.gender = gender
                doctor.rating = rating
                doctor.review_count = review_count
                doctor.insurance_companies = insurance_companies
                doctor.languages = ["ar", "en"]
                doctor.consultation_fee = fee
                doctor.follow_up_fee = fee // 2
                doctor.default_slot_minutes = 20
                doctor.is_active = True
            for dow in range(7):
                schedule = (await session.execute(select(DoctorSchedule).where(DoctorSchedule.organization_id == org.id, DoctorSchedule.doctor_id == doctor.id, DoctorSchedule.day_of_week == dow))).scalar_one_or_none()
                if schedule is None:
                    session.add(DoctorSchedule(organization_id=org.id, doctor_id=doctor.id, day_of_week=dow,
                                               start_time=time(9, 0), end_time=time(17, 0), slot_minutes=20, buffer_minutes=5, valid_from=date.today()))
                else:
                    schedule.start_time = time(9, 0)
                    schedule.end_time = time(17, 0)
                    schedule.slot_minutes = 20
                    schedule.buffer_minutes = 5
                    schedule.valid_from = date.today()
                    schedule.valid_to = None
            doctors.append(doctor)

        patients = []
        for i in range(1, 21):
            phone = f"+2010{10000000 + i}"
            patient = (await session.execute(select(Patient).where(Patient.organization_id == org.id, Patient.phone_e164 == phone))).scalar_one_or_none()
            if patient is None:
                patient = Patient(organization_id=org.id, mrn=f"MRN-{i:05d}", first_name=f"مريض{i}", last_name="VITA", date_of_birth=date(1980 + i % 20, 1, 1), gender=Gender.UNSPECIFIED,
                                  phone_e164=phone, email=f"patient{i}@example.eg", preferred_language="ar", primary_branch_id=branches[i % 2].id)
                session.add(patient)
                await session.flush()
            patients.append(patient)

        existing_count = await session.scalar(select(func.count()).select_from(Appointment).where(Appointment.organization_id == org.id))
        if existing_count and existing_count >= 30:
            print(f"VITA demo data ready: {len(specialties)} specialties, {len(doctors)} active demo doctors, 20 patients.")
            return

        now = datetime.now(UTC)
        for i in range(30):
            doctor = doctors[i % len(doctors)]
            patient = patients[i % len(patients)]
            start = now - timedelta(days=i % 30, hours=i % 8)
            appt = Appointment(organization_id=org.id, reference_code=f"VT-{secrets.token_hex(4).upper()}", branch_id=doctor.branch_id,
                               doctor_id=doctor.id, patient_id=patient.id, specialty_id=doctor.specialty_id,
                               status=[AppointmentStatus.CONFIRMED, AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW][i % 4],
                               source=AppointmentSource.WEB, visit_type=VisitType.IN_PERSON, start_at=start, end_at=start + timedelta(minutes=20),
                               reason_for_visit="زيارة روتينية", fee_amount=doctor.consultation_fee,
                               status_reason="تم تسجيل الحالة كنموذج تجريبي" if i % 4 in (2, 3) else None)
            session.add(appt)
        print(f"Seeded VITA: 1 organization, {len(branches)} demo branches, {len(specialties)} specialties, {len(doctors)} active demo doctors, 20 patients, 30 appointments.")


if __name__ == "__main__":
    asyncio.run(main())
