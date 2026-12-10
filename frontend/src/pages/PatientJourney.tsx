import { useEffect, useState } from 'react';
import { Activity, ArrowUpRight, CalendarDays, HeartPulse, LoaderCircle, ShieldCheck, UserRound } from 'lucide-react';
import { Link, Navigate } from 'react-router-dom';
import { LanguageSwitcher } from '@/components/AppShell';
import JourneyTimeline from '@/components/charts/JourneyTimeline';
import LabResultsChart from '@/components/charts/LabResultsChart';
import TreatmentProgress from '@/components/charts/TreatmentProgress';
import UpcomingAppointments from '@/components/charts/UpcomingAppointments';
import VitalsChart from '@/components/charts/VitalsChart';
import type { JourneyVisit, LabComparison, PatientAppointment, PatientMedication, VitalReading } from '@/components/charts/types';
import { useLanguage } from '@/context/LanguageContext';
import { ApiRequestError, api, clearSession, getStoredToken } from '@/services/api/client';
import './PatientJourney.css';

type PatientProfile = {
  id: string;
  name: string;
  mrn: string;
  photoUrl: string;
  doctor: string;
  diagnosis: string;
};

type JourneyData = {
  patientId: string;
  profile: PatientProfile;
  visits: JourneyVisit[];
  vitals: VitalReading[];
  medications: PatientMedication[];
  labs: LabComparison[];
  appointments: PatientAppointment[];
  profileIsMock: boolean;
  visitsAreMock: boolean;
  vitalsAreMock: boolean;
  medicationsAreMock: boolean;
  labsAreMock: boolean;
  appointmentsAreMock: boolean;
};

const asRecord = (value: unknown): Record<string, unknown> | null => typeof value === 'object' && value !== null && !Array.isArray(value) ? value as Record<string, unknown> : null;
const asString = (value: unknown): string => typeof value === 'string' ? value : '';
const asNumber = (value: unknown): number | null => typeof value === 'number' && Number.isFinite(value) ? value : typeof value === 'string' && value.trim() && Number.isFinite(Number(value)) ? Number(value) : null;
const recordValue = (record: Record<string, unknown> | null, ...keys: string[]): unknown => {
  if (!record) return undefined;
  for (const key of keys) if (record[key] !== undefined && record[key] !== null) return record[key];
  return undefined;
};
const unwrapRecord = (value: unknown, ...keys: string[]): Record<string, unknown> | null => {
  const record = asRecord(value);
  for (const key of keys) {
    const nested = asRecord(record?.[key]);
    if (nested) return nested;
  }
  return record;
};
const arrayValue = (value: unknown, ...keys: string[]): unknown[] => {
  if (Array.isArray(value)) return value;
  const record = asRecord(value);
  for (const key of keys) if (Array.isArray(record?.[key])) return record[key] as unknown[];
  return [];
};
const formatDate = (value: string): string => {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toISOString();
};

async function tokenScopedPatientId(token: string): Promise<string> {
  try {
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(token));
    return `demo-${Array.from(new Uint8Array(digest)).slice(0, 12).map((part) => part.toString(16).padStart(2, '0')).join('')}`;
  } catch {
    let first = 2166136261;
    let second = 5381;
    for (let index = 0; index < token.length; index += 1) {
      first = Math.imul(first ^ token.charCodeAt(index), 16777619);
      second = Math.imul(second, 33) ^ token.charCodeAt(index);
    }
    return `demo-${(first >>> 0).toString(16)}${(second >>> 0).toString(16)}`;
  }
}

function makeMockData(patientId: string): JourneyData {
  const now = new Date();
  const daysAgo = (days: number): string => {
    const date = new Date(now);
    date.setDate(date.getDate() - days);
    return date.toISOString();
  };
  const monthsAgo = (months: number): string => {
    const date = new Date(now);
    date.setMonth(date.getMonth() - months);
    return date.toISOString();
  };
  const visits: JourneyVisit[] = [
    { id: `${patientId}-visit-1`, date: daysAgo(10), doctor: 'Dr. Lina Farouk', specialty: 'Internal medicine', diagnosis: 'Follow-up · blood sugar review', medications: ['Metformin · 500 mg'], status: 'completed' },
    { id: `${patientId}-visit-2`, date: daysAgo(44), doctor: 'Dr. Lina Farouk', specialty: 'Internal medicine', diagnosis: 'Treatment plan review', medications: ['Metformin · 500 mg', 'Vitamin D · 1000 IU'], status: 'completed' },
    { id: `${patientId}-visit-3`, date: daysAgo(86), doctor: 'Dr. Elias Nassar', specialty: 'Endocrinology', diagnosis: 'Type 2 diabetes assessment', medications: ['Metformin · 500 mg'], status: 'missed' },
    { id: `${patientId}-visit-4`, date: daysAgo(128), doctor: 'Dr. Lina Farouk', specialty: 'Internal medicine', diagnosis: 'Initial consultation', medications: ['Metformin · 500 mg'], status: 'cancelled' },
    { id: `${patientId}-visit-5`, date: daysAgo(-18), doctor: 'Dr. Lina Farouk', specialty: 'Internal medicine', diagnosis: 'Upcoming care review', medications: ['Metformin · 500 mg'], status: 'upcoming' },
  ];
  const vitals: VitalReading[] = [
    { date: monthsAgo(5), bloodPressure: 142, glucose: 176, weight: 84.2 },
    { date: monthsAgo(4), bloodPressure: 138, glucose: 158, weight: 83.1 },
    { date: monthsAgo(3), bloodPressure: 134, glucose: 142, weight: 82.4 },
    { date: monthsAgo(2), bloodPressure: 130, glucose: 126, weight: 81.7 },
    { date: monthsAgo(1), bloodPressure: 126, glucose: 112, weight: 80.9 },
    { date: daysAgo(2), bloodPressure: 122, glucose: 98, weight: 80.2 },
  ];
  const appointments: PatientAppointment[] = [{ id: `${patientId}-next`, doctor: 'Dr. Lina Farouk', specialty: 'Internal medicine', date: daysAgo(-18), location: 'VITA Cairo Sanctuary', status: 'CONFIRMED' }];
  return {
    patientId,
    profile: { id: patientId, name: `Demo patient ${patientId.slice(-4).toUpperCase()}`, mrn: `DEMO-${patientId.slice(-6).toUpperCase()}`, photoUrl: '', doctor: 'Dr. Lina Farouk', diagnosis: 'Type 2 diabetes · under care' },
    visits,
    vitals,
    medications: [
      { id: `${patientId}-med-1`, name: 'Metformin', dose: '500 mg', schedule: 'After breakfast and dinner' },
      { id: `${patientId}-med-2`, name: 'Vitamin D', dose: '1000 IU', schedule: 'Once daily · morning' },
      { id: `${patientId}-med-3`, name: 'Omega-3', dose: '1000 mg', schedule: 'Once daily · with food' },
    ],
    labs: [
      { id: `${patientId}-lab-1`, name: 'HbA1c', oldValue: 9.2, newValue: 6.8, unit: '%', state: 'improved' },
      { id: `${patientId}-lab-2`, name: 'Cholesterol', oldValue: 240, newValue: 190, unit: 'mg/dL', state: 'improved' },
    ],
    appointments,
    profileIsMock: true,
    visitsAreMock: true,
    vitalsAreMock: true,
    medicationsAreMock: true,
    labsAreMock: true,
    appointmentsAreMock: true,
  };
}

function normalizeProfile(value: unknown, fallback: PatientProfile): { profile: PatientProfile; isMock: boolean } {
  const record = unwrapRecord(value, 'patient', 'data');
  const id = asString(recordValue(record, 'id', 'patient_id'));
  const firstName = asString(recordValue(record, 'first_name', 'firstName'));
  const lastName = asString(recordValue(record, 'last_name', 'lastName'));
  const name = asString(recordValue(record, 'name', 'full_name')) || [firstName, lastName].filter(Boolean).join(' ');
  if (!id) return { profile: fallback, isMock: true };
  return {
    profile: {
      id,
      name: name || fallback.name,
      mrn: asString(recordValue(record, 'mrn', 'medical_record_number')) || fallback.mrn,
      photoUrl: asString(recordValue(record, 'photo_url', 'avatar_url', 'photo')),
      doctor: asString(recordValue(record, 'doctor_name', 'primary_doctor')) || fallback.doctor,
      diagnosis: asString(recordValue(record, 'current_diagnosis', 'diagnosis')) || fallback.diagnosis,
    },
    isMock: !name,
  };
}

function normalizeVisit(value: unknown, index: number, patientId: string): JourneyVisit | null {
  const record = asRecord(value);
  if (!record) return null;
  const date = asString(recordValue(record, 'start_at', 'date', 'visit_date', 'created_at'));
  if (!date) return null;
  const doctorRecord = asRecord(record.doctor);
  const rawStatus = asString(recordValue(record, 'status', 'visit_status')).toUpperCase();
  const status: JourneyVisit['status'] = rawStatus.includes('CANCEL') ? 'cancelled' : rawStatus.includes('NO_SHOW') || rawStatus.includes('MISSED') ? 'missed' : rawStatus.includes('CONFIRM') || rawStatus.includes('SCHEDULE') || rawStatus.includes('REQUEST') ? 'upcoming' : 'completed';
  const medicationValues = arrayValue(recordValue(record, 'medications', 'prescriptions'), 'items');
  return {
    id: asString(recordValue(record, 'id', 'visit_id', 'appointment_id')) || `${patientId}-api-visit-${index}`,
    date: formatDate(date),
    doctor: asString(recordValue(record, 'doctor_name')) || asString(recordValue(doctorRecord, 'name', 'full_name')) || 'Care team',
    specialty: asString(recordValue(record, 'specialty', 'specialty_name')) || asString(recordValue(doctorRecord, 'specialty')) || 'Specialist',
    diagnosis: asString(recordValue(record, 'diagnosis', 'reason_for_visit', 'assessment', 'chief_complaint')) || 'Clinical visit',
    medications: medicationValues.map((item) => {
      const medication = asRecord(item);
      return asString(recordValue(medication, 'name', 'medication_name'));
    }).filter(Boolean),
    status,
  };
}

function normalizeVitals(value: unknown): VitalReading[] {
  const root = unwrapRecord(value, 'emr', 'data');
  const source = recordValue(root, 'vitals', 'vital_signs', 'readings');
  return arrayValue(source, 'items').flatMap((item): VitalReading[] => {
    const record = asRecord(item);
    const date = asString(recordValue(record, 'date', 'recorded_at', 'created_at'));
    const bp = asNumber(recordValue(record, 'systolic', 'blood_pressure', 'bloodPressure'));
    const glucose = asNumber(recordValue(record, 'glucose', 'blood_sugar', 'blood_glucose'));
    const weight = asNumber(recordValue(record, 'weight', 'weight_kg'));
    if (!date || bp === null || glucose === null || weight === null) return [];
    return [{ date: formatDate(date), bloodPressure: bp, glucose, weight }];
  });
}

function normalizeMedications(value: unknown, patientId: string): PatientMedication[] {
  const root = unwrapRecord(value, 'emr', 'data');
  return arrayValue(recordValue(root, 'medications', 'prescriptions'), 'items').flatMap((item, index): PatientMedication[] => {
    const record = asRecord(item);
    const name = asString(recordValue(record, 'name', 'medication_name'));
    if (!name) return [];
    return [{ id: asString(recordValue(record, 'id')) || `${patientId}-med-${index}`, name, dose: asString(recordValue(record, 'dose', 'dosage')) || 'As prescribed', schedule: asString(recordValue(record, 'schedule', 'frequency')) || 'As directed' }];
  });
}

function normalizeLabs(value: unknown, patientId: string): LabComparison[] {
  const root = unwrapRecord(value, 'emr', 'data');
  return arrayValue(recordValue(root, 'lab_results', 'labs', 'laboratory_results'), 'items').flatMap((item, index): LabComparison[] => {
    const record = asRecord(item);
    const name = asString(recordValue(record, 'name', 'test_name'));
    const oldValue = asNumber(recordValue(record, 'previous_value', 'old_value', 'before'));
    const newValue = asNumber(recordValue(record, 'value', 'new_value', 'after'));
    if (!name || oldValue === null || newValue === null) return [];
    const rawState = asString(recordValue(record, 'state', 'status')).toLowerCase();
    const state: LabComparison['state'] = rawState.includes('wors') ? 'worsened' : rawState.includes('stable') || oldValue === newValue ? 'stable' : 'improved';
    return [{ id: asString(recordValue(record, 'id')) || `${patientId}-lab-${index}`, name, oldValue, newValue, unit: asString(recordValue(record, 'unit')) || '', state }];
  });
}

function normalizeAppointments(value: unknown, patientId: string): PatientAppointment[] {
  return arrayValue(value, 'appointments', 'items', 'data').flatMap((item, index): PatientAppointment[] => {
    const record = asRecord(item);
    const date = asString(recordValue(record, 'start_at', 'date', 'appointment_date'));
    if (!date) return [];
    const doctor = asRecord(record?.doctor);
    const branch = asRecord(record?.branch);
    return [{
      id: asString(recordValue(record, 'id', 'appointment_id')) || `${patientId}-appointment-${index}`,
      doctor: asString(recordValue(record, 'doctor_name')) || asString(recordValue(doctor, 'name', 'full_name')) || 'Care team',
      specialty: asString(recordValue(record, 'specialty', 'specialty_name')) || asString(recordValue(doctor, 'specialty')) || 'Specialist',
      date: formatDate(date),
      location: asString(recordValue(record, 'clinic', 'location', 'branch_name')) || asString(recordValue(branch, 'name')) || 'VITA clinic',
      status: asString(recordValue(record, 'status')) || 'CONFIRMED',
    }];
  });
}

async function loadJourney(token: string): Promise<JourneyData> {
  const [patientResult, emrResult, appointmentsResult] = await Promise.allSettled([
    api.getCurrentPatient(),
    api.getCurrentEmr(),
    api.getCurrentAppointments(),
  ]);
  const results = [patientResult, emrResult, appointmentsResult];
  const unauthorized = results.some((result) => result.status === 'rejected' && result.reason instanceof ApiRequestError && result.reason.status === 401);
  if (unauthorized) throw new ApiRequestError(401, 'Sign in again');

  const remotePatient = patientResult.status === 'fulfilled' ? patientResult.value : null;
  const remoteEmr = emrResult.status === 'fulfilled' ? emrResult.value : null;
  const remoteAppointments = appointmentsResult.status === 'fulfilled' ? appointmentsResult.value : null;
  const patientRecord = unwrapRecord(remotePatient, 'patient', 'data');
  const patientIdFromApi = asString(recordValue(patientRecord, 'id', 'patient_id'));
  const patientId = patientIdFromApi || await tokenScopedPatientId(token);
  const mock = makeMockData(patientId);
  const profileResult = normalizeProfile(remotePatient, mock.profile);
  const remoteVisits = [
    ...arrayValue(recordValue(unwrapRecord(remoteEmr, 'emr', 'data'), 'visits', 'encounters'), 'items'),
    ...arrayValue(remoteAppointments, 'appointments', 'items', 'data'),
  ].map((item, index) => normalizeVisit(item, index, patientId)).filter((visit): visit is JourneyVisit => visit !== null);
  const vitalRows = normalizeVitals(remoteEmr);
  const medications = normalizeMedications(remoteEmr, patientId);
  const labs = normalizeLabs(remoteEmr, patientId);
  const appointments = normalizeAppointments(remoteAppointments, patientId);
  const hasPatientData = !!patientIdFromApi;
  const hasEmrData = vitalRows.length > 0 || medications.length > 0 || labs.length > 0;
  const hasAppointmentData = appointments.length > 0;
  const visits = (remoteVisits.length ? remoteVisits : mock.visits).sort((a, b) => b.date.localeCompare(a.date));
  const currentDiagnosis = asString(recordValue(patientRecord, 'current_diagnosis', 'diagnosis')) || profileResult.profile.diagnosis;
  const currentDoctor = asString(recordValue(patientRecord, 'doctor_name', 'primary_doctor')) || profileResult.profile.doctor;

  return {
    patientId,
    profile: { ...profileResult.profile, doctor: currentDoctor, diagnosis: currentDiagnosis },
    visits,
    vitals: vitalRows.length ? vitalRows : mock.vitals,
    medications: medications.length ? medications : mock.medications,
    labs: labs.length ? labs : mock.labs,
    appointments: appointments.length ? appointments : mock.appointments,
    profileIsMock: !hasPatientData || profileResult.isMock,
    visitsAreMock: remoteVisits.length === 0,
    vitalsAreMock: vitalRows.length === 0,
    medicationsAreMock: medications.length === 0,
    labsAreMock: labs.length === 0,
    appointmentsAreMock: !hasAppointmentData,
  };
}

export default function PatientJourney() {
  const { t, lang } = useLanguage();
  const [journey, setJourney] = useState<JourneyData | null>(null);
  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [treatmentCompletion, setTreatmentCompletion] = useState(0);
  const token = getStoredToken();

  useEffect(() => {
    if (!token) return;
    let active = true;
    setLoading(true);
    setJourney(null);
    setAuthError(false);
    setLoadError(false);
    loadJourney(token).then((data) => {
      if (active) setJourney(data);
    }).catch((error: unknown) => {
      if (!active) return;
      setJourney(null);
      if (error instanceof ApiRequestError && error.status === 401) {
        clearSession();
        setAuthError(true);
      } else {
        setLoadError(true);
      }
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [token]);

  if (authError) return <main className="journey-message-screen"><ShieldCheck size={30} /><h1>{t('Sign in again')}</h1><p>{t('Your session has expired. Sign in again to view your private health record.')}</p><Link className="button button-dark" to="/login">{t('Go to login')}</Link></main>;
  if (!token) return <Navigate to="/login" replace />;
  if (loading) return <main className="journey-loading"><LoaderCircle className="spin" size={24} /><span>{t('Loading your health journey')}</span></main>;
  if (loadError || !journey) return <main className="journey-message-screen"><Activity size={28} /><h1>{t('Journey unavailable')}</h1><p>{t('Your private record could not be loaded. Please try again later.')}</p><Link className="button button-dark" to="/login">{t('Go to login')}</Link></main>;

  const visitsByDate = [...journey.visits].sort((a, b) => a.date.localeCompare(b.date));
  const firstVisit = visitsByDate[0]?.date;
  const lastVisit = visitsByDate[visitsByDate.length - 1]?.date;
  const latestVital = [...journey.vitals].sort((a, b) => a.date.localeCompare(b.date))[journey.vitals.length - 1];
  const dateLocale = lang === 'ar' ? 'ar-EG' : 'en';
  const displayDate = (date: string | undefined): string => date ? new Date(date).toLocaleDateString(dateLocale, { day: 'numeric', month: 'short', year: 'numeric' }) : t('Not available');
  const anyMock = journey.profileIsMock || journey.visitsAreMock || journey.vitalsAreMock || journey.medicationsAreMock || journey.labsAreMock || journey.appointmentsAreMock;

  return <div className="patient-journey-page">
    <aside className="journey-sidebar">
      <Link to="/" className="journey-brand">VITA<span>+</span></Link>
      <p className="journey-sidebar-label">{t('Patient space')}</p>
      <Link className="journey-sidebar-link active" to="/patient/journey"><HeartPulse size={17} />{t('My Health Journey')}</Link>
      <Link className="journey-sidebar-link" to="/booking"><CalendarDays size={17} />{t('Book an appointment')}</Link>
      <div className="journey-sidebar-footer"><ShieldCheck size={17} /><span>{t('Private patient account')}</span></div>
    </aside>
    <main className="journey-main">
      <header className="journey-topbar"><div><span className="journey-topbar-kicker">{t('Your personal care record')}</span><span className="journey-secure"><ShieldCheck size={15} />{t('Private and secure')}</span></div><LanguageSwitcher /></header>
      <div className="journey-content">
        <div className="journey-page-title"><div><p className="eyebrow">{t('Patient space')}</p><h1>{t('My Health Journey')}</h1></div>{anyMock && <span className="journey-demo-label">{t('Sample data')}</span>}</div>
        <section className="journey-profile-panel">
          <div className="journey-profile-photo">{journey.profile.photoUrl ? <img src={journey.profile.photoUrl} alt={journey.profile.name} /> : <><img src="https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=320&q=82" alt="" /><span><UserRound size={24} /></span></>}</div>
          <div className="journey-profile-main"><p className="eyebrow">{t('Your care, in one place')}</p><h2>{journey.profile.name}</h2><div className="journey-patient-id"><span>{t('Medical record number')}</span><strong>{journey.profile.mrn}</strong></div><div className="journey-profile-facts"><div><span>{t('Treating doctor')}</span><strong>{journey.profile.doctor}</strong></div><div><span>{t('Current diagnosis')}</span><strong>{journey.profile.diagnosis}</strong></div><div><span>{t('First visit')}</span><strong>{displayDate(firstVisit)}</strong></div><div><span>{t('Last visit')}</span><strong>{displayDate(lastVisit)}</strong></div></div></div>
          <Link className="button button-dark journey-book-button" to="/booking">{t('Book a new visit')}<ArrowUpRight size={17} /></Link>
        </section>
        <section className="journey-stat-grid" aria-label={t('Care summary')}>
          <article className="journey-stat-card"><span className="journey-stat-icon stat-green"><CalendarDays size={19} /></span><span>{t('Total visits')}</span><strong>{journey.visits.length}</strong><small>{t('Visits on your timeline')}</small></article>
          <article className="journey-stat-card"><span className="journey-stat-icon stat-blue"><Activity size={19} /></span><span>{t('Latest blood pressure')}</span><strong>{latestVital?.bloodPressure ?? '—'}<small> mmHg</small></strong><small>{latestVital ? displayDate(latestVital.date) : t('Not available')}</small></article>
          <article className="journey-stat-card"><span className="journey-stat-icon stat-red"><HeartPulse size={19} /></span><span>{t('Latest blood sugar')}</span><strong>{latestVital?.glucose ?? '—'}<small> mg/dL</small></strong><small>{latestVital ? displayDate(latestVital.date) : t('Not available')}</small></article>
          <article className="journey-stat-card"><span className="journey-stat-icon stat-gold"><ShieldCheck size={19} /></span><span>{t('Treatment completion')}</span><strong>{treatmentCompletion}<small>%</small></strong><small>{t('Care plan progress')}</small></article>
        </section>
        <div className="journey-content-grid">
          <JourneyTimeline visits={journey.visits} isMock={journey.visitsAreMock} />
          <VitalsChart readings={journey.vitals} isMock={journey.vitalsAreMock} />
          <TreatmentProgress patientId={journey.patientId} medications={journey.medications} isMock={journey.medicationsAreMock} onCompletionChange={setTreatmentCompletion} />
          <LabResultsChart results={journey.labs} isMock={journey.labsAreMock} />
          <UpcomingAppointments appointments={journey.appointments} isMock={journey.appointmentsAreMock} />
        </div>
      </div>
    </main>
  </div>;
}