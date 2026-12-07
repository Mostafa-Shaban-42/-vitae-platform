import { FormEvent, useEffect, useState } from "react";
import { ArrowRight, CalendarClock, LoaderCircle, UserPlus } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, type PatientRecord } from "@/services/api/client";
import { useLanguage } from "@/context/LanguageContext";

export function PatientDirectory() {
  const { t } = useLanguage();
  const [patients, setPatients] = useState<PatientRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api.listPatients().then((result) => {
      if (active) setPatients(result);
    }).catch((loadError: unknown) => {
      if (active) setError(loadError instanceof Error ? loadError.message : t("Patient list could not be loaded."));
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [t]);

  return (
    <div className="portal-page">
      <div className="portal-page-heading">
        <div><p className="eyebrow">{t("Patient records")}</p><h1>{t("Patients")}</h1></div>
        <Link to="/portal/patients/new" className="button button-dark"><UserPlus size={17} /> {t("Register patient")}</Link>
      </div>
      {error && <p className="form-error" role="alert">{t(error)}</p>}
      <section className="portal-card">
        <div className="portal-card-heading"><div><p className="eyebrow">{t("Clinic directory")}</p><h2>{t("Registered patients")}</h2></div><span className="status-pill status-confirmed">{loading ? "—" : patients.length}</span></div>
        <div className="schedule-list">
          {loading ? <div className="loading-state"><LoaderCircle className="spin" size={20} /> {t("Loading patient records")}</div> : patients.map((patient) => (
            <div className="schedule-row" key={patient.id}>
              <div><strong>{patient.first_name} {patient.last_name}</strong><span>{patient.mrn} · {patient.date_of_birth}</span></div>
              <Link to={`/portal/patients/${patient.id}/book`} className="text-link">{t("Book appointment")} <ArrowRight size={15} /></Link>
            </div>
          ))}
          {!loading && !error && patients.length === 0 && <p className="form-note">{t("No patients are registered yet.")}</p>}
        </div>
      </section>
    </div>
  );
}

export function PatientRegistration() {
  const { t, lang } = useLanguage();
  const navigate = useNavigate();
  const [branches, setBranches] = useState<Array<{ id: string; name: string }>>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [values, setValues] = useState({
    first_name: "",
    last_name: "",
    date_of_birth: "",
    gender: "UNSPECIFIED",
    phone_e164: "",
    email: "",
    primary_branch_id: "",
  });

  useEffect(() => {
    api.listStaffBranches().then(setBranches).catch(() => setBranches([]));
  }, []);

  const update = (field: keyof typeof values, value: string): void => {
    setValues((current) => ({ ...current, [field]: value }));
  };

  const submit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const patient = await api.createPatient({
        first_name: values.first_name,
        last_name: values.last_name,
        date_of_birth: values.date_of_birth,
        gender: values.gender,
        phone_e164: values.phone_e164 || null,
        email: values.email || null,
        preferred_language: lang,
        primary_branch_id: values.primary_branch_id || null,
      });
      navigate(`/portal/patients/${patient.id}/book`);
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : t("Patient registration failed."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="portal-page">
      <Link to="/portal/patients" className="back-link"><ArrowRight size={16} className="back-arrow" /> {t("Back to patients")}</Link>
      <div className="portal-page-heading"><div><p className="eyebrow">{t("Patient records")}</p><h1>{t("Register patient")}</h1></div></div>
      <form className="portal-card booking-form" onSubmit={submit}>
        {error && <p className="form-error" role="alert">{t(error)}</p>}
        <div className="form-row">
          <label>{t("First name")}<input autoComplete="given-name" required value={values.first_name} onChange={(event) => update("first_name", event.target.value)} /></label>
          <label>{t("Last name")}<input autoComplete="family-name" required value={values.last_name} onChange={(event) => update("last_name", event.target.value)} /></label>
        </div>
        <div className="form-row">
          <label>{t("Date of birth")}<input type="date" required max={api.getToday()} value={values.date_of_birth} onChange={(event) => update("date_of_birth", event.target.value)} /></label>
          <label>{t("Gender")}<select value={values.gender} onChange={(event) => update("gender", event.target.value)}><option value="UNSPECIFIED">{t("Unspecified")}</option><option value="FEMALE">{t("Female")}</option><option value="MALE">{t("Male")}</option><option value="OTHER">{t("Other")}</option></select></label>
        </div>
        <div className="form-row">
          <label>{t("Phone number")}<input type="tel" autoComplete="tel" value={values.phone_e164} onChange={(event) => update("phone_e164", event.target.value)} /></label>
          <label>{t("Email address")}<input type="email" autoComplete="email" value={values.email} onChange={(event) => update("email", event.target.value)} /></label>
        </div>
        <label>{t("Primary sanctuary")}<select value={values.primary_branch_id} onChange={(event) => update("primary_branch_id", event.target.value)}><option value="">{t("No primary branch")}</option>{branches.map((branch) => <option value={branch.id} key={branch.id}>{branch.name}</option>)}</select></label>
        <button className="button button-dark" disabled={submitting}>{submitting ? <><LoaderCircle className="spin" size={17} /> {t("Registering patient")}</> : <>{t("Register and continue to booking")} <ArrowRight size={17} /></>}</button>
      </form>
    </div>
  );
}

export function DoctorOnboarding() {
  const { t } = useLanguage();
  const navigate = useNavigate();
  const [branches, setBranches] = useState<Array<{ id: string; name: string }>>([]);
  const [specialties, setSpecialties] = useState<Array<{ id: string; name_en: string; name_ar?: string | null }>>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [days, setDays] = useState<number[]>([]);
  const [values, setValues] = useState({
    full_name: "",
    email: "",
    branch_id: "",
    specialty_id: "",
    license_number: "",
    title: "Dr.",
    consultation_fee: "",
    follow_up_fee: "",
    slot_minutes: "20",
    start_time: "",
    end_time: "",
    buffer_minutes: "0",
  });
  const weekdays = [t("Monday"), t("Tuesday"), t("Wednesday"), t("Thursday"), t("Friday"), t("Saturday"), t("Sunday")];

  useEffect(() => {
    Promise.all([api.listStaffBranches(), api.listStaffSpecialties()]).then(([nextBranches, nextSpecialties]) => {
      setBranches(nextBranches);
      setSpecialties(nextSpecialties);
    }).catch((loadError: unknown) => setError(loadError instanceof Error ? loadError.message : t("Clinic setup data could not be loaded.")));
  }, [t]);

  const update = (field: keyof typeof values, value: string): void => {
    setValues((current) => ({ ...current, [field]: value }));
  };

  const toggleDay = (day: number): void => {
    setDays((current) => current.includes(day) ? current.filter((value) => value !== day) : [...current, day].sort());
  };

  const submit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (!days.length) {
      setError(t("Choose at least one clinic weekday."));
      return;
    }
    if (values.end_time <= values.start_time) {
      setError(t("Schedule end time must be after its start time."));
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      await api.onboardDoctor({
        full_name: values.full_name,
        email: values.email,
        branch_id: values.branch_id,
        specialty_id: values.specialty_id,
        license_number: values.license_number,
        title: values.title,
        languages: ["en", "ar"],
        consultation_fee: Number(values.consultation_fee),
        follow_up_fee: Number(values.follow_up_fee),
        default_slot_minutes: Number(values.slot_minutes),
        schedules: days.map((day_of_week) => ({
          day_of_week,
          start_time: values.start_time,
          end_time: values.end_time,
          slot_minutes: Number(values.slot_minutes),
          buffer_minutes: Number(values.buffer_minutes),
        })),
      });
      navigate("/portal/patients");
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : t("Doctor setup failed."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="portal-page">
      <Link to="/portal/dashboard" className="back-link"><ArrowRight size={16} className="back-arrow" /> {t("Back to today")}</Link>
      <div className="portal-page-heading"><div><p className="eyebrow">{t("Clinic setup")}</p><h1>{t("Add specialist and schedule")}</h1></div></div>
      <p className="form-note">{t("Provider sign-in stays disabled until an authorized account is provisioned separately.")}</p>
      <form className="portal-card booking-form" onSubmit={submit}>
        {error && <p className="form-error" role="alert">{t(error)}</p>}
        <div className="form-row">
          <label>{t("Doctor name")}<input required value={values.full_name} onChange={(event) => update("full_name", event.target.value)} /></label>
          <label>{t("Work email")}<input type="email" required value={values.email} onChange={(event) => update("email", event.target.value)} /></label>
        </div>
        <div className="form-row">
          <label>{t("Sanctuary")}<select required value={values.branch_id} onChange={(event) => update("branch_id", event.target.value)}><option value="">{t("Select a location")}</option>{branches.map((branch) => <option value={branch.id} key={branch.id}>{branch.name}</option>)}</select></label>
          <label>{t("Specialty")}<select required value={values.specialty_id} onChange={(event) => update("specialty_id", event.target.value)}><option value="">{t("Select a specialty")}</option>{specialties.map((specialty) => <option value={specialty.id} key={specialty.id}>{specialty.name_ar || specialty.name_en}</option>)}</select></label>
        </div>
        <div className="form-row">
          <label>{t("Medical license number")}<input required value={values.license_number} onChange={(event) => update("license_number", event.target.value)} /></label>
          <label>{t("Professional title")}<input required value={values.title} onChange={(event) => update("title", event.target.value)} /></label>
        </div>
        <div className="form-row">
          <label>{t("Consultation fee")}<input type="number" min="0" step="0.01" required value={values.consultation_fee} onChange={(event) => update("consultation_fee", event.target.value)} /></label>
          <label>{t("Follow-up fee")}<input type="number" min="0" step="0.01" required value={values.follow_up_fee} onChange={(event) => update("follow_up_fee", event.target.value)} /></label>
        </div>
        <div className="weekday-picker"><span>{t("Clinic weekdays")}</span><div>{weekdays.map((label, index) => <label key={label}><input type="checkbox" checked={days.includes(index)} onChange={() => toggleDay(index)} />{label}</label>)}</div></div>
        <div className="form-row">
          <label>{t("Opens at")}<input type="time" required value={values.start_time} onChange={(event) => update("start_time", event.target.value)} /></label>
          <label>{t("Closes at")}<input type="time" required value={values.end_time} onChange={(event) => update("end_time", event.target.value)} /></label>
        </div>
        <div className="form-row">
          <label>{t("Slot length in minutes")}<input type="number" min="5" max="240" step="5" required value={values.slot_minutes} onChange={(event) => update("slot_minutes", event.target.value)} /></label>
          <label>{t("Buffer between visits in minutes")}<input type="number" min="0" max="120" step="5" required value={values.buffer_minutes} onChange={(event) => update("buffer_minutes", event.target.value)} /></label>
        </div>
        <button className="button button-dark" disabled={submitting || !branches.length || !specialties.length}>{submitting ? <><LoaderCircle className="spin" size={17} /> {t("Saving clinic schedule")}</> : <>{t("Add doctor and availability")} <ArrowRight size={17} /></>}</button>
      </form>
    </div>
  );
}

type Slot = { start_at: string; end_at: string };

export function PatientAppointmentBooking() {
  const { t, lang } = useLanguage();
  const { id: patientId } = useParams();
  const [branches, setBranches] = useState<Array<{ id: string; name: string }>>([]);
  const [doctors, setDoctors] = useState<Array<{ id: string; name: string; specialty: string; branchId?: string }>>([]);
  const [branchId, setBranchId] = useState("");
  const [doctorId, setDoctorId] = useState("");
  const [date, setDate] = useState(api.getToday());
  const [visitType, setVisitType] = useState("IN_PERSON");
  const [reason, setReason] = useState("");
  const [slots, setSlots] = useState<Slot[]>([]);
  const [selectedStart, setSelectedStart] = useState("");
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [appointmentId, setAppointmentId] = useState("");

  useEffect(() => {
    api.listStaffBranches().then(setBranches).catch((loadError: unknown) => setError(loadError instanceof Error ? loadError.message : t("Clinic locations could not be loaded.")));
    api.listStaffDoctors().then(setDoctors).catch((loadError: unknown) => setError(loadError instanceof Error ? loadError.message : t("Specialists could not be loaded.")));
  }, [t]);

  useEffect(() => {
    if (!doctorId || !date) {
      setSlots([]);
      setSelectedStart("");
      return;
    }
    let active = true;
    setLoading(true);
    setError("");
    api.listStaffSlots(doctorId, date).then((result) => {
      if (active) {
        setSlots(result);
        setSelectedStart("");
      }
    }).catch((loadError: unknown) => {
      if (active) setError(loadError instanceof Error ? loadError.message : t("Appointment times could not be loaded."));
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [doctorId, date, t]);

  const availableDoctors = doctors.filter((doctor) => !branchId || doctor.branchId === branchId);
  const selectedSlot = slots.find((slot) => slot.start_at === selectedStart);
  const formatTime = (value: string): string => new Date(value).toLocaleTimeString(lang === "ar" ? "ar-EG" : "en", { hour: "2-digit", minute: "2-digit" });

  const submit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (!patientId || !doctorId || !selectedSlot) return;
    setSubmitting(true);
    setError("");
    try {
      const result = await api.bookAppointment({
        patient_id: patientId,
        doctor_id: doctorId,
        start_at: selectedSlot.start_at,
        end_at: selectedSlot.end_at,
        visit_type: visitType,
        source: "RECEPTION",
        reason_for_visit: reason || null,
      });
      setAppointmentId(result.id);
    } catch (bookingError) {
      setError(bookingError instanceof Error ? bookingError.message : t("Appointment could not be created."));
    } finally {
      setSubmitting(false);
    }
  };

  if (appointmentId) return <div className="portal-page"><div className="portal-card"><p className="eyebrow">{t("Appointment booked")}</p><h1>{t("The appointment is in the clinic schedule.")}</h1><p>{t("Reference")}: {appointmentId}</p><Link to="/portal/dashboard" className="button button-dark">{t("Return to schedule")} <ArrowRight size={17} /></Link></div></div>;

  return (
    <div className="portal-page">
      <Link to="/portal/patients" className="back-link"><ArrowRight size={16} className="back-arrow" /> {t("Back to patients")}</Link>
      <div className="portal-page-heading"><div><p className="eyebrow">{t("Patient ID")}: {patientId?.slice(0, 8)}</p><h1>{t("Book appointment")}</h1></div></div>
      <form className="portal-card booking-form" onSubmit={submit}>
        {error && <p className="form-error" role="alert">{t(error)}</p>}
        <div className="form-row">
          <label>{t("Sanctuary")}<select required value={branchId} onChange={(event) => { setBranchId(event.target.value); setDoctorId(""); }}><option value="">{t("Select a location")}</option>{branches.map((branch) => <option value={branch.id} key={branch.id}>{branch.name}</option>)}</select></label>
          <label>{t("Specialist")}<select required value={doctorId} onChange={(event) => setDoctorId(event.target.value)}><option value="">{t("Select a specialist")}</option>{availableDoctors.map((doctor) => <option value={doctor.id} key={doctor.id}>{doctor.name} · {t(doctor.specialty)}</option>)}</select></label>
        </div>
        {branches.length === 0 && <p className="form-error">{t("No active clinic locations are configured for this organization.")}</p>}
        {branchId && availableDoctors.length === 0 && <div className="form-note"><p>{t("No active doctors are configured for this clinic location.")}</p><Link to="/portal/doctors/new" className="text-link">{t("Add specialist and schedule")} <ArrowRight size={15} /></Link></div>}
        <div className="form-row">
          <label>{t("Date")}<input type="date" min={api.getToday()} required value={date} onChange={(event) => setDate(event.target.value)} /></label>
          <label>{t("Visit type")}<select value={visitType} onChange={(event) => setVisitType(event.target.value)}><option value="IN_PERSON">{t("In person")}</option><option value="TELEMEDICINE">{t("Telemedicine")}</option><option value="FOLLOW_UP">{t("Follow-up")}</option></select></label>
        </div>
        <div className="slot-header"><span>{t("Available appointments")}</span><span><CalendarClock size={15} /> {t("Clinic time")}</span></div>
        <div className="slot-grid">
          {loading ? <div className="loading-state"><LoaderCircle className="spin" size={20} /> {t("Finding suitable times")}</div> : slots.map((slot) => <button type="button" className={selectedStart === slot.start_at ? "slot selected" : "slot"} key={slot.start_at} onClick={() => setSelectedStart(slot.start_at)}>{formatTime(slot.start_at)}</button>)}
          {!loading && doctorId && slots.length === 0 && <p className="form-note">{t("No available times for this specialist and date.")}</p>}
        </div>
        <label>{t("Reason for visit")}<textarea rows={3} value={reason} onChange={(event) => setReason(event.target.value)} /></label>
        <button className="button button-dark" disabled={submitting || !selectedSlot}>{submitting ? <><LoaderCircle className="spin" size={17} /> {t("Booking appointment")}</> : <>{t("Confirm appointment")} <ArrowRight size={17} /></>}</button>
      </form>
    </div>
  );
}