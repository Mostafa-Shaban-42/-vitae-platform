import { demoDoctors, services, type Doctor } from '@/data/vitae';

export type ApiRequestOptions = RequestInit & { organizationId?: string; idempotencyKey?: string };
export type ApiMode = 'live' | 'demo';
export type PatientSummary = {
  patient_id?: string;
  allergies?: Array<{ id?: string; substance?: string; severity?: string }>;
  conditions?: Array<{ id?: string; name?: string; status?: string }>;
  medications?: Array<{ id?: string; name?: string; dose?: string; status?: string }>;
  name?: string;
  status?: string;
  lastVisit?: string;
  careFocus?: string;
};
export type PatientRecord = {
  id: string;
  mrn: string;
  first_name: string;
  last_name: string;
  date_of_birth: string;
  gender: string;
  phone_e164?: string | null;
};
export type CurrentIdentity = {
  user_id: string;
  organization_id: string | null;
  roles: string[];
  permissions: string[];
};
export type AdminAnalyticsOverview = {
  appointments_today: number;
  doctors_total: number;
  patients_total: number;
  revenue_today: number;
  no_show_rate: number;
  occupancy_rate: number;
  waitlist_count: number;
};
export type AdminAppointment = {
  id: string;
  organization_id: string;
  branch_id: string;
  doctor_id: string;
  patient_id: string;
  start_at: string;
  end_at: string;
  status: string;
  visit_type: string;
  source: string;
  reason_for_visit?: string | null;
  created_at: string;
};
export type AdminInvoice = {
  id: string;
  invoice_number: string;
  patient_id: string;
  status: string;
  currency: string;
  total: number;
  amount_paid: number;
  balance_due: number;
  issued_at: string | null;
};

const demoMode = import.meta.env.DEV && import.meta.env.VITE_DEMO_MODE === 'true';
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '');
const TOKEN_KEY = 'vitae_access_token';
const ORGANIZATION_KEY = 'vitae_organization_id';

export class ApiRequestError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
    this.name = 'ApiRequestError';
  }
}

export const getStoredToken = (): string | null => sessionStorage.getItem(TOKEN_KEY);
export const getOrganizationId = (): string | null => sessionStorage.getItem(ORGANIZATION_KEY);
export const storeSession = (accessToken: string, organizationId?: string): void => {
  sessionStorage.setItem(TOKEN_KEY, accessToken);
  if (organizationId) sessionStorage.setItem(ORGANIZATION_KEY, organizationId);
};
export const clearSession = (): void => {
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(ORGANIZATION_KEY);
};

const request = async <T>(path: string, options: ApiRequestOptions = {}): Promise<T> => {
  if (!API_BASE_URL) throw new Error('VITE_API_BASE_URL is required outside development.');
  const headers = new Headers(options.headers);
  headers.set('Content-Type', 'application/json');
  const token = getStoredToken();
  const organizationId = options.organizationId || getOrganizationId();
  if (token) headers.set('Authorization', 'Bearer ' + token);
  if (organizationId) headers.set('X-Organization-ID', organizationId);
  if (options.idempotencyKey) headers.set('Idempotency-Key', options.idempotencyKey);

  const response = await fetch(API_BASE_URL + path, { ...options, headers });
  if (!response.ok) {
    let message = 'حصلت مشكلة صغيرة عندنا، ولا يهمك، جرب تاني بعد دقيقة وأنا معاك';
    try {
      const body = await response.json() as { detail?: unknown; error?: { message?: unknown } };
      if (typeof body.error?.message === 'string') message = body.error.message;
      else if (typeof body.detail === 'string') message = body.detail;
    } catch {
      // Friendly fallback already set above.
    }
    throw new ApiRequestError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
};

const id = (): string => crypto.randomUUID();
const today = (): string => new Date().toISOString().slice(0, 10);

const normalizeDoctor = (record: unknown): Doctor | null => {
  if (typeof record !== 'object' || record === null) return null;
  const doctor = record as Record<string, unknown>;
  if (typeof doctor.id !== 'string' || typeof doctor.name !== 'string') return null;
  const nameParts = doctor.name.split(/\s+/).filter((part) => part && part !== 'Dr.');
  return {
    id: doctor.id,
    name: doctor.name,
    professionalTitle: typeof doctor.professional_title === 'string' ? doctor.professional_title : undefined,
    specialty: typeof doctor.specialty === 'string' ? doctor.specialty : 'Specialist',
    specialtyArabic: typeof doctor.specialty_ar === 'string' ? doctor.specialty_ar : undefined,
    specialtyId: typeof doctor.specialty_id === 'string' ? doctor.specialty_id : undefined,
    branch: typeof doctor.branch === 'string' ? doctor.branch : '',
    branchId: typeof doctor.branch_id === 'string' ? doctor.branch_id : undefined,
    clinicCity: typeof doctor.clinic_city === 'string' ? doctor.clinic_city : undefined,
    clinicAddress: typeof doctor.clinic_address === 'string' ? doctor.clinic_address : undefined,
    clinicPhone: typeof doctor.clinic_phone === 'string' ? doctor.clinic_phone : undefined,
    consultationFee: typeof doctor.consultation_fee === 'number' ? doctor.consultation_fee : typeof doctor.consultation_fee === 'string' ? Number(doctor.consultation_fee) : undefined,
    followUpFee: typeof doctor.follow_up_fee === 'number' ? doctor.follow_up_fee : typeof doctor.follow_up_fee === 'string' ? Number(doctor.follow_up_fee) : undefined,
    education: Array.isArray(doctor.education) ? doctor.education.filter((item): item is string => typeof item === 'string') : [],
    experienceYears: typeof doctor.experience_years === 'number' ? doctor.experience_years : undefined,
    photoUrl: typeof doctor.photo_url === 'string' ? doctor.photo_url : undefined,
    rating: typeof doctor.rating === 'number' ? doctor.rating : undefined,
    reviewCount: typeof doctor.review_count === 'number' ? doctor.review_count : undefined,
    gender: doctor.gender === 'male' || doctor.gender === 'female' ? doctor.gender : undefined,
    insuranceCompanies: Array.isArray(doctor.insurance_companies) ? doctor.insurance_companies.filter((company): company is string => typeof company === 'string') : undefined,
    languages: Array.isArray(doctor.languages) ? doctor.languages.filter((language): language is string => typeof language === 'string') : [],
    initials: nameParts.slice(0, 2).map((part) => part[0]).join('').toUpperCase(),
    bio: typeof doctor.bio === 'string' ? doctor.bio : '',
  };
};

export const api = {
  mode: (demoMode ? 'demo' : 'live') as ApiMode,
  async listDoctors(specialtyId?: string): Promise<typeof demoDoctors> {
    try {
      const query = specialtyId ? '?specialty_id=' + encodeURIComponent(specialtyId) : '';
      const result = await request<unknown>('/v1/doctors/public' + query);
      if (Array.isArray(result)) return result.map(normalizeDoctor).filter((doctor): doctor is Doctor => doctor !== null);
      return demoMode ? demoDoctors : [];
    } catch {
      return demoMode ? demoDoctors : [];
    }
  },
  async listSpecialties(): Promise<Array<{ id: string; name_en: string; name_ar?: string | null }>> {
    try {
      const result = await request<unknown>('/v1/tenancy/specialties/public');
      if (Array.isArray(result)) return result.filter((item): item is { id: string; name_en: string; name_ar?: string | null } => typeof item === 'object' && item !== null && typeof (item as Record<string, unknown>).id === 'string' && typeof (item as Record<string, unknown>).name_en === 'string');
    } catch {
      return [];
    }
    return [];
  },
  async getPublicDoctor(doctorId: string): Promise<Doctor | null> {
    try {
      const result = await request<unknown>('/v1/doctors/public/' + encodeURIComponent(doctorId));
      return normalizeDoctor(result);
    } catch {
      return demoMode ? demoDoctors.find((doctor) => doctor.id === doctorId) ?? null : null;
    }
  },
  async listStaffDoctors(): Promise<Doctor[]> {
    const result = await request<unknown>('/v1/doctors');
    if (!Array.isArray(result)) return [];
    return result.map(normalizeDoctor).filter((doctor): doctor is Doctor => doctor !== null);
  },
  async listBranches(): Promise<Array<{ id: string; name: string; city?: string }>> {
    try {
      const result = await request<unknown>('/v1/tenancy/branches/public');
      if (Array.isArray(result)) return result as Array<{ id: string; name: string; city?: string }>;
      return demoMode ? [{ id: 'demo-branch', name: 'Cairo Sanctuary', city: 'Cairo' }] : [];
    } catch {
      return demoMode ? [{ id: 'demo-branch', name: 'Cairo Sanctuary', city: 'Cairo' }] : [];
    }
  },
  async listStaffBranches(): Promise<Array<{ id: string; name: string; city?: string }>> {
    return request('/v1/tenancy/branches');
  },
  async listStaffSpecialties(): Promise<Array<{ id: string; name_en: string; name_ar?: string | null }>> {
    return request('/v1/tenancy/specialties');
  },
  async onboardDoctor(payload: Record<string, unknown>): Promise<{ id: string; user_id: string; schedule_count: number; login_enabled: boolean }> {
    return request('/v1/doctors/onboard', { method: 'POST', body: JSON.stringify(payload) });
  },
  async listStaffSlots(doctorId: string, targetDate: string): Promise<Array<{ start_at: string; end_at: string }>> {
    const result = await request<{ slots?: Array<{ start_at: string; end_at: string }> }>('/v1/appointments/slots?doctor_id=' + encodeURIComponent(doctorId) + '&target_date=' + encodeURIComponent(targetDate));
    return Array.isArray(result.slots) ? result.slots : [];
  },
  async listPatients(): Promise<PatientRecord[]> {
    return request('/v1/patients');
  },
  async createPatient(payload: Record<string, unknown>): Promise<{ id: string; mrn: string }> {
    return request('/v1/patients', { method: 'POST', body: JSON.stringify(payload) });
  },
  async listSlots(doctorId: string, targetDate: string, includeUnavailable = false): Promise<Array<{ start_at: string; end_at: string; available: boolean }>> {
    try {
      const include = includeUnavailable ? '&include_unavailable=true' : '';
      const result = await request<{ slots?: Array<{ start_at: string; end_at: string; available?: boolean }> }>('/v1/appointments/public/slots?doctor_id=' + encodeURIComponent(doctorId) + '&target_date=' + encodeURIComponent(targetDate) + include);
      if (Array.isArray(result.slots)) return result.slots.map((slot) => ({ ...slot, available: slot.available !== false }));
    } catch {
      if (demoMode) return ['09:20', '10:40', '13:15', '15:00'].map((time) => ({ start_at: targetDate + 'T' + time + ':00', end_at: targetDate + 'T' + time + ':00', available: true }));
    }
    return demoMode ? ['09:20', '10:40', '13:15', '15:00'].map((time) => ({ start_at: targetDate + 'T' + time + ':00', end_at: targetDate + 'T' + time + ':00', available: true })) : [];
  },
  async bookAppointment(payload: Record<string, unknown>): Promise<{ id: string; status: string; confirmation_code?: string; demo?: boolean }> {
    if (demoMode) {
      const bookingId = id();
      return { id: bookingId, status: 'PENDING_CONFIRMATION', confirmation_code: 'VITA-' + bookingId.slice(0, 8).toUpperCase(), demo: true };
    }
    const patient = payload.patient as { first_name: string; last_name?: string; email?: string; phone_e164: string } | undefined;
    const publicPayload = {
      doctor_id: payload.doctor_id,
      start_at: payload.start_at,
      end_at: payload.end_at,
      patient_first_name: patient?.first_name,
      patient_last_name: patient?.last_name,
      phone_e164: patient?.phone_e164,
      email: patient?.email,
      reason_for_visit: payload.reason_for_visit || 'حجز موعد عبر VITA',
    };
    try {
      const result = await request<{ appointment_id: string; status: string; confirmation_code: string }>('/v1/appointments/public/book', { method: 'POST', body: JSON.stringify(publicPayload), idempotencyKey: id() });
      return { id: result.appointment_id, status: result.status, confirmation_code: result.confirmation_code };
    } catch (error) {
      if (error instanceof ApiRequestError) {
        if (error.status === 422) throw new Error('الرقم ده شكله ناقص رقم، ممكن تراجعه معايا؟ المفروض يبدأ بـ 01 ويكون 11 رقم');
        if (error.status === 409) throw new Error('المعاد ده اتحجز للأسف، بس جرب معاد تاني قريب وأنا معاك');
        if (error.status === 404) throw new Error('الدكتور ده مش موجود دلوقتي، تحب أرشحلك دكتور تاني في نفس التخصص؟');
      }
      throw new Error('حصلت مشكلة صغيرة عندنا، ولا يهمك، جرب تاني بعد دقيقة وأنا معاك');
    }
  },
  async joinWaitlist(payload: Record<string, unknown>): Promise<{ id: string; status: string; demo?: boolean }> {
    if (demoMode) return { id: id(), status: 'ACTIVE', demo: true };
    try {
      return await request('/v1/appointments/waitlist', { method: 'POST', body: JSON.stringify(payload) });
    } catch (error) {
      if (error instanceof ApiRequestError) throw error;
      throw new Error('The waitlist service is unavailable. You were not added to the waitlist.');
    }
  },
  async login(email: string, password: string): Promise<{ access_token: string; organization_id?: string; demo?: boolean }> {
    if (demoMode) return { access_token: 'demo-session', organization_id: 'demo-organization', demo: true };
    try {
      return await request('/v1/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) });
    } catch (error) {
      if (error instanceof ApiRequestError) throw error;
      throw new Error('Sign-in failed. Check your credentials and connection, then try again.');
    }
  },
  async listAppointments(): Promise<Array<{ id: string; patient: string; time: string; service: string; status: string }>> {
    try {
      const result = await request<unknown>('/v1/appointments');
      if (Array.isArray(result)) {
        return result.flatMap((record): Array<{ id: string; patient: string; time: string; service: string; status: string }> => {
          if (typeof record !== 'object' || record === null) return [];
          const appointment = record as Record<string, unknown>;
          if (typeof appointment.id !== 'string' || typeof appointment.start_at !== 'string') return [];
          const startAt = new Date(appointment.start_at);
          return [{
            id: appointment.id,
            patient: typeof appointment.patient_id === 'string' ? 'Patient ' + appointment.patient_id.slice(0, 8) : 'Patient',
            time: Number.isNaN(startAt.getTime()) ? appointment.start_at : startAt.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }),
            service: typeof appointment.reason_for_visit === 'string' && appointment.reason_for_visit ? appointment.reason_for_visit : 'Appointment',
            status: typeof appointment.status === 'string' ? appointment.status : 'UNKNOWN',
          }];
        });
      }
    } catch {
      if (!demoMode) throw new Error('Appointment data is unavailable.');
    }
    return demoMode ? [
      { id: 'appt-1', patient: 'Demo patient · A. N.', time: '09:20', service: 'Preventive review', status: 'CONFIRMED' },
      { id: 'appt-2', patient: 'Demo patient · S. R.', time: '10:40', service: 'Precision consultation', status: 'CHECKED_IN' },
      { id: 'appt-3', patient: 'Demo patient · M. K.', time: '13:15', service: 'Preventive review', status: 'PENDING_CONFIRMATION' },
    ] : [];
  },
  async listWaitlist(): Promise<Array<{ id: string; patient: string; request: string; priority: string }>> {
    try {
      const result = await request<unknown>('/v1/appointments/waitlist');
      if (Array.isArray(result)) {
        return result.flatMap((record): Array<{ id: string; patient: string; request: string; priority: string }> => {
          if (typeof record !== 'object' || record === null) return [];
          const entry = record as Record<string, unknown>;
          if (typeof entry.id !== 'string') return [];
          const dateRange = [entry.earliest_date, entry.latest_date].filter((value): value is string => typeof value === 'string').join(' – ');
          return [{
            id: entry.id,
            patient: typeof entry.patient_id === 'string' ? 'Patient ' + entry.patient_id.slice(0, 8) : 'Patient',
            request: dateRange || 'Waitlist request',
            priority: typeof entry.priority === 'number' ? String(entry.priority) : 'Standard',
          }];
        });
      }
    } catch {
      if (!demoMode) throw new Error('Waitlist data is unavailable.');
    }
    return demoMode ? [
      { id: 'wait-1', patient: 'Demo patient · N. H.', request: 'Any morning · Preventive medicine', priority: 'High' },
      { id: 'wait-2', patient: 'Demo patient · R. J.', request: 'Next available · Preventive care', priority: 'Standard' },
    ] : [];
  },
  async transitionAppointment(appointmentId: string, targetStatus: string): Promise<boolean> {
    try {
      await request('/v1/appointments/' + appointmentId + '/transition', { method: 'POST', body: JSON.stringify({ target_status: targetStatus }) });
      return true;
    } catch {
      return false;
    }
  },
  async getPatientSummary(patientId: string): Promise<PatientSummary> {
    try {
      return await request<PatientSummary>('/v1/emr/patients/' + patientId + '/summary');
    } catch {
      if (demoMode) return { patient_id: patientId, name: 'Demo patient · A. N.', status: 'Active care', lastVisit: '12 November 2026', careFocus: 'Preventive health review' };
      throw new Error('The patient record could not be loaded.');
    }
  },
  async getCurrentPatient(): Promise<unknown> {
    return request<unknown>('/v1/patients/me');
  },
  async getCurrentEmr(): Promise<unknown> {
    return request<unknown>('/v1/emr/me');
  },
  async getCurrentAppointments(): Promise<unknown> {
    return request<unknown>('/v1/appointments/me');
  },
  async getCurrentIdentity(): Promise<CurrentIdentity> {
    return request<CurrentIdentity>('/v1/auth/me');
  },
  async getAdminAnalyticsOverview(): Promise<AdminAnalyticsOverview> {
    return request<AdminAnalyticsOverview>('/v1/analytics/overview');
  },
  async getAdminDoctorAnalytics(): Promise<{ data: Array<{ doctor_id: string; appointments: number; fee: number }> }> {
    return request('/v1/analytics/doctors');
  },
  async getAdminAppointmentTrend(days = 30): Promise<{ data: Array<{ date: string; count: number }> }> {
    return request('/v1/analytics/appointments/trend?days=' + encodeURIComponent(String(days)));
  },
  async getAdminAppointments(): Promise<AdminAppointment[]> {
    const result = await request<AdminAppointment[] | { data?: AdminAppointment[] }>('/v1/appointments?limit=100');
    return Array.isArray(result) ? result : Array.isArray(result.data) ? result.data : [];
  },
  async getAdminInvoices(): Promise<AdminInvoice[]> {
    const result = await request<{ data?: AdminInvoice[] }>('/v1/billing/invoices?limit=200');
    return Array.isArray(result.data) ? result.data : [];
  },
  async updateDoctor(doctorId: string, payload: Record<string, unknown>): Promise<void> {
    await request('/v1/doctors/' + encodeURIComponent(doctorId), { method: 'PATCH', body: JSON.stringify(payload) });
  },
  async deleteDoctor(doctorId: string): Promise<void> {
    await request('/v1/doctors/' + encodeURIComponent(doctorId), { method: 'DELETE' });
  },
  async addDoctorSchedule(doctorId: string, payload: Record<string, unknown>): Promise<void> {
    await request('/v1/doctors/' + encodeURIComponent(doctorId) + '/schedules', { method: 'POST', body: JSON.stringify(payload) });
  },
  async verifyAudit(): Promise<{ verified: boolean; message: string }> {
    try {
      const result = await request<{ verified?: boolean; checked_rows?: number }>('/v1/audit/verify-chain');
      return {
        verified: result.verified === true,
        message: result.verified === true
          ? 'Verified ' + (result.checked_rows ?? 0) + ' audit records.'
          : 'Audit verification detected an integrity issue.',
      };
    } catch {
      return demoMode ? { verified: true, message: 'Demo chain verified for this session.' } : { verified: false, message: 'Audit verification service is unavailable.' };
    }
  },
  async listAuditLogs(): Promise<Array<{ action: string; actor: string; time: string }>> {
    try {
      const result = await request<unknown>('/v1/audit/logs');
      if (Array.isArray(result)) {
        return result.flatMap((record): Array<{ action: string; actor: string; time: string }> => {
          if (typeof record !== 'object' || record === null) return [];
          const audit = record as Record<string, unknown>;
          if (typeof audit.action !== 'string' || typeof audit.occurred_at !== 'string') return [];
          return [{
            action: audit.action,
            actor: typeof audit.actor_user_id === 'string' ? audit.actor_user_id : 'System',
            time: audit.occurred_at,
          }];
        });
      }
    } catch {
      if (!demoMode) throw new Error('Audit records are unavailable.');
    }
    return demoMode ? [
      { action: 'Patient summary viewed', actor: 'Clinical team · Demo', time: 'Today, 08:42' },
      { action: 'Consent record updated', actor: 'Clinical team · Demo', time: 'Yesterday, 16:10' },
      { action: 'Appointment status changed', actor: 'Reception · Demo', time: 'Yesterday, 09:24' },
    ] : [];
  },
  getDemoServices: () => services,
  getToday: today,
  async assistantChat(message: string, context: Record<string, unknown> = {}): Promise<{ reply: string; suggested_actions: string[]; next_step: string }> {
    let sessionId = localStorage.getItem('vita-session');
    if (!sessionId) {
      sessionId = crypto.randomUUID();
      localStorage.setItem('vita-session', sessionId);
    }
    try {
      return await request('/v1/ai/assistant/chat', { method: 'POST', body: JSON.stringify({ message, session_id: sessionId, context }) });
    } catch (error) {
      if (error instanceof ApiRequestError && error.status === 429) throw new Error('طلبت كتير مرة واحدة، ولا يهمك استنى دقيقة صغيرة وأنا معاك');
      throw new Error('حصلت مشكلة صغيرة عندنا، ولا يهمك، جرب تاني بعد دقيقة وأنا معاك');
    }
  },
};
