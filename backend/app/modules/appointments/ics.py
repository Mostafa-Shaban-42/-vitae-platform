"""RFC-5545 .ics calendar invitation generator using icalendar."""
from datetime import UTC, datetime
import uuid
from icalendar import Calendar, Event, vCalAddress, vText


def build_appointment_ics(
    *,
    appointment_id: uuid.UUID,
    reference_code: str,
    start_at: datetime,
    end_at: datetime,
    doctor_name: str,
    branch_name: str,
    branch_address: str,
    patient_email: str,
    cancelled: bool = False,
) -> bytes:
    cal = Calendar()
    cal.add("prodid", "-//VITAE HealthTech Platform//Appointments//EN")
    cal.add("version", "2.0")
    cal.add("method", "CANCEL" if cancelled else "REQUEST")

    event = Event()
    event.add("uid", f"appt-{appointment_id}@vitae-health.example")
    event.add("dtstamp", datetime.now(UTC))
    event.add("dtstart", start_at.astimezone(UTC))
    event.add("dtend", end_at.astimezone(UTC))
    event.add("summary", f"Medical Consultation — Dr. {doctor_name} ({reference_code})")
    event.add("location", vText(f"{branch_name} - {branch_address}".strip(" -")))
    event.add("description", f"VITAE Appointment Reference: {reference_code}")
    event.add("status", "CANCELLED" if cancelled else "CONFIRMED")

    organizer = vCalAddress("MAILTO:appointments@vitae-health.example")
    organizer.params["cn"] = vText("VITAE Medical Center")
    event["organizer"] = organizer

    attendee = vCalAddress(f"MAILTO:{patient_email}")
    attendee.params["ROLE"] = vText("REQ-PARTICIPANT")
    event.add("attendee", attendee, encode=0)

    cal.add_component(event)
    return cal.to_ical()