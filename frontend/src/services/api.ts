import { Baby, Bone, Brain, Ear, Eye, Heart, HeartHandshake, MessageCircle, Sparkles, Stethoscope, type LucideIcon } from 'lucide-react';

export type Specialty = { id: string | number; name: string; description: string; iconName: string; icon: LucideIcon; doctorsCount: number; isActive: boolean };
export type Doctor = { id: string | number; name: string; specialty: string; availability: string; price: string; rating: string; image: string; phone?: string; bio?: string; status?: string };
export type Appointment = { id: string | number; patient: string; doctor: string; date: string; status: string; patient_phone?: string; confirmation_code?: string };
export type CreateDoctorInput = { name: string; specialty: string; price: string; phone: string; bio: string };
export type CreateSpecialtyInput = { name: string; iconName: string; description: string };
export type AuthUser = { id: string; email: string; full_name: string; organization_id?: string; roles: string[]; permissions: string[] };
export type AuthResult = { access_token: string; refresh_token: string; token_type: string; expires_in: number; user: AuthUser };
export type PublicBookingInput = { doctor_id: string; patient_name: string; patient_phone: string; patient_email?: string; start_at: string; end_at?: string; reason?: string };
export type PublicBookingResult = { id: string; confirmation_code: string; doctor_name: string; specialty?: string; start_at: string; patient_name: string; status: string };
export type TimeSlot = { start_at: string; end_at: string; label: string; dateLabel: string; timeLabel: string; isAvailable: boolean };
export type WorkingHoursInput = { day: number; enabled: boolean; start: string; end: string };

const specialtyIcons: Record<string, LucideIcon> = { Heart, Sparkles, Bone, Brain, Baby, Stethoscope, Ear, Eye, MessageCircle, HeartHandshake };
const fallbackImages = [
  'https://images.pexels.com/photos/32115957/pexels-photo-32115957.jpeg?auto=compress&cs=tinysrgb&h=650&w=940',
  'https://images.pexels.com/photos/32115905/pexels-photo-32115905.jpeg?auto=compress&cs=tinysrgb&h=650&w=940',
  'https://images.pexels.com/photos/7578810/pexels-photo-7578810.jpeg?auto=compress&cs=tinysrgb&h=650&w=940',
  'https://images.pexels.com/photos/28755708/pexels-photo-28755708.jpeg?auto=compress&cs=tinysrgb&h=650&w=940',
  'https://images.pexels.com/photos/37272297/pexels-photo-37272297.jpeg?auto=compress&cs=tinysrgb&h=650&w=940',
];

const TOKEN_KEY = 'token';
const localSpecialtiesKey = 'vita-specialties-admin';
const localDoctorsKey = 'vita-doctors-admin';
const deletedDoctorsKey = 'vita-deleted-doctors';
const deletedSpecialtiesKey = 'vita-deleted-specialties';
export const BOOKING_BUFFER_MIN = 30;
export const BOOKING_TIMEZONE = 'Africa/Cairo';

export function getToken(): string | null { return localStorage.getItem(TOKEN_KEY); }
export function isLoggedIn(): boolean { return !!getToken(); }
export function logout(): void { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem('vitae_user'); }

function getStored<T>(key: string): T | null { try { const value = localStorage.getItem(key); return value ? JSON.parse(value) as T : null; } catch { return null; } }
function setStored<T>(key: string, value: T): void { localStorage.setItem(key, JSON.stringify(value)); }
function getDeletedIds(key: string): string[] { return getStored<string[]>(key) ?? []; }
function addDeletedId(key: string, id: string | number): void { const list = getDeletedIds(key); if (!list.includes(String(id))) setStored(key, [...list, String(id)]); }
function authHeaders(): HeadersInit { const token = getToken(); return token ? { Authorization: 'Bearer ' + token } : {}; }

export function normalizePhoneToE164(raw: string): string | null {
  let digits = raw.replace(/[\s\-()]/g, '');
  if (digits.startsWith('+')) digits = digits.slice(1);
  if (digits.startsWith('0020')) digits = digits.slice(4);
  else if (digits.startsWith('20') && digits.length === 12) digits = digits.slice(2);
  if (digits.startsWith('0')) digits = digits.slice(1);
  if (!/^1\d{9}$/.test(digits)) return null;
  return '+20' + digits;
}
export function isValidEgyptPhone(raw: string): boolean { return normalizePhoneToE164(raw) !== null; }

export function friendlyError(status: number, backendMessage?: string): string {
  if (status === 401) return 'جلستك انتهت. من فضلك سجّل دخول مرة أخرى، وبعدها حاول من جديد.';
  if (status === 403) return 'عذراً، حسابك الحالي لا يملك صلاحية المدير. سجّل دخول بحساب مدير لتكمل هذه الخطوة.';
  if (status === 404) return 'عذراً، لم نجد هذا العنصر. ربما تم حذفه من قبل.';
  if (status === 422) return backendMessage ? 'من فضلك راجع البيانات: ' + backendMessage : 'من فضلك راجع البيانات المدخلة، هناك حقل غير مكتمل أو غير صحيح.';
  if (status === 409) return backendMessage && backendMessage.includes('SLOT_UNAVAILABLE') ? 'عذراً، المعاد ده مش من مواعيد الدكتور في الباك. اختار معاد من اللي ظاهرين بس، ومتكتبش معاد من عندك.' : 'عذراً، المعاد ده اتحجز خلاص أو مش متاح. من فضلك اختار معاد تاني.';
  if (status === 400) return 'عذراً، لا يمكن تغيير حالة هذا الحجز. ربما انتهى أو تم إلغاؤه من قبل.';
  if (status >= 500) return 'الخادم يواجه مشكلة مؤقتة الآن. من فضلك انتظر قليلاً وحاول مرة أخرى.';
  if (backendMessage) return backendMessage;
  return 'حدث أمر غير متوقع. من فضلك حاول مرة أخرى.';
}

async function requestJson(path: string, init: RequestInit = {}): Promise<unknown> {
  const response = await fetch(path, { ...init, headers: { 'Content-Type': 'application/json', ...authHeaders(), ...(init.headers ?? {}) } });
  if (!response.ok) {
    let backendMessage = '';
    let backendCode = '';
    try {
      const body = await response.json();
      const err = (body as { error?: { message?: string; code?: string }; message?: string; detail?: string }).error;
      if (err?.message) backendMessage = err.message;
      if (err?.code) backendCode = err.code;
      else if (typeof (body as { message?: unknown }).message === 'string') backendMessage = (body as { message: string }).message;
      else if (typeof (body as { detail?: unknown }).detail === 'string') backendMessage = (body as { detail: string }).detail;
      else if (Array.isArray((body as { detail?: unknown }).detail)) backendMessage = ((body as { detail: unknown[] }).detail.map((d) => { const r = d as Record<string, unknown>; const loc = Array.isArray(r.loc) ? r.loc.join('.') : ''; return `${loc}: ${String(r.msg ?? '')}`; }).join(' | '));
    } catch { /* no body */ }
    if (backendCode) backendMessage = backendCode + ': ' + backendMessage;
    throw new Error(friendlyError(response.status, backendMessage));
  }
  return response.status === 204 ? null : await response.json();
}

function listFromPayload(payload: unknown): unknown[] { if (Array.isArray(payload)) return payload; if (typeof payload === 'object' && payload !== null) { const value = payload as Record<string, unknown>; for (const key of ['data', 'items', 'results', 'slots', 'working_hours']) if (Array.isArray(value[key])) return value[key]; } return []; }
function asRecord(value: unknown): Record<string, unknown> { return typeof value === 'object' && value !== null ? value as Record<string, unknown> : {}; }
function normalizeSpecialty(value: unknown, index: number): Specialty | null {
  const item = asRecord(value);
  const name = typeof item.name_en === 'string' && item.name_en ? item.name_en : typeof item.name === 'string' && item.name ? item.name : typeof item.name_ar === 'string' ? item.name_ar : '';
  if (!name) return null;
  const code = typeof item.code === 'string' ? item.code : '';
  const iconMap: Record<string, string> = { CARDIO: 'Heart', ORTHO: 'Bone', INTERNAL: 'Stethoscope', PEDIATRICS: 'Baby', DERMA: 'Sparkles', OBGYN: 'HeartHandshake', DENTAL: 'Sparkles', OPHTHALMOLOGY: 'Eye', NEURO: 'Brain', ENT: 'Ear', PSYCH: 'MessageCircle' };
  const iconName = typeof item.icon === 'string' && item.icon ? item.icon : iconMap[code] ?? 'Stethoscope';
  return { id: typeof item.id === 'string' || typeof item.id === 'number' ? item.id : 'api-specialty-' + index, name, description: typeof item.name_ar === 'string' ? item.name_ar : typeof item.description === 'string' ? item.description : '', iconName, icon: specialtyIcons[iconName] ?? Stethoscope, doctorsCount: typeof item.doctors_count === 'number' ? item.doctors_count : 0, isActive: item.is_active !== false };
}
function normalizeDoctor(value: unknown, index: number): Doctor | null { const item = asRecord(value); const name = typeof item.name === 'string' ? item.name : typeof item.full_name === 'string' ? item.full_name : ''; if (!name) return null; const specialtyValue = item.specialty; const specialty = typeof specialtyValue === 'string' ? specialtyValue : typeof specialtyValue === 'object' && specialtyValue !== null && typeof (specialtyValue as Record<string, unknown>).name === 'string' ? (specialtyValue as Record<string, unknown>).name as string : typeof item.specialty_name === 'string' ? item.specialty_name : typeof item.specialty_name_en === 'string' ? item.specialty_name_en : 'Internal Medicine'; return { id: typeof item.id === 'string' || typeof item.id === 'number' ? item.id : 'api-doctor-' + index, name, specialty, availability: typeof item.availability === 'string' ? item.availability : 'Appointments available', price: String(item.price ?? item.consultation_fee ?? 'EGP 500'), rating: String(item.rating ?? '4.8'), image: typeof item.image === 'string' ? item.image : typeof item.photo_url === 'string' ? item.photo_url : fallbackImages[index % fallbackImages.length], phone: typeof item.phone === 'string' ? item.phone : undefined, bio: typeof item.bio === 'string' ? item.bio : undefined, status: typeof item.status === 'string' ? item.status : 'Active' }; }

function saveAuth(result: AuthResult): AuthResult { localStorage.setItem(TOKEN_KEY, result.access_token); localStorage.setItem('vitae_user', JSON.stringify(result.user)); return result; }
export async function login(email: string, password: string): Promise<AuthResult> { const payload = await requestJson('/v1/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }); return saveAuth(payload as AuthResult); }
export async function register(full_name: string, email: string, password: string, phone?: string): Promise<AuthResult> { const normalizedPhone = phone ? normalizePhoneToE164(phone) ?? phone : undefined; const payload = await requestJson('/v1/auth/register', { method: 'POST', body: JSON.stringify({ full_name, email, password, phone: normalizedPhone }) }); return saveAuth(payload as AuthResult); }
export async function getMe(): Promise<AuthUser | null> { if (!getToken()) return null; try { const payload = await requestJson('/v1/auth/me'); return payload as AuthUser; } catch { return null; } }
export function getStoredUser(): AuthUser | null { const raw = localStorage.getItem('vitae_user'); if (!raw) return null; try { return JSON.parse(raw) as AuthUser; } catch { return null; } }

export async function getSpecialties(includeInactive = false): Promise<Specialty[]> {
  let fromApi: Specialty[] = [];
  try { const payload = await requestJson(includeInactive ? '/v1/tenancy/specialties/public?include_inactive=true' : '/v1/tenancy/specialties/public'); fromApi = listFromPayload(payload).map(normalizeSpecialty).filter((v): v is Specialty => v !== null); } catch { fromApi = []; }
  const local = (getStored<Specialty[]>(localSpecialtiesKey) ?? []).map((s) => ({ ...s, icon: specialtyIcons[s.iconName] ?? Stethoscope }));
  const deleted = new Set(getDeletedIds(deletedSpecialtiesKey));
  const merged = new Map<string, Specialty>();
  for (const s of [...fromApi, ...local]) { if (!deleted.has(String(s.id))) merged.set(String(s.id) + '|' + s.name, s); }
  const all = [...merged.values()];
  return includeInactive ? all : all.filter((s) => s.isActive);
}

export async function getDoctors(): Promise<Doctor[]> {
  let fromApi: Doctor[] = [];
  try { const payload = await requestJson('/v1/doctors/public'); fromApi = listFromPayload(payload).map(normalizeDoctor).filter((v): v is Doctor => v !== null); } catch { fromApi = []; }
  const local = getStored<Doctor[]>(localDoctorsKey) ?? [];
  const deleted = new Set(getDeletedIds(deletedDoctorsKey));
  const merged = new Map<string, Doctor>();
  for (const d of [...fromApi, ...local]) { if (!deleted.has(String(d.id))) merged.set(String(d.id) + '|' + d.name, d); }
  return [...merged.values()];
}

export async function createSpecialty(input: CreateSpecialtyInput): Promise<Specialty> {
  const payload = await requestJson('/api/specialties', { method: 'POST', body: JSON.stringify({ name: input.name, icon: input.iconName, description: input.description }) });
  const created = normalizeSpecialty(payload, Date.now());
  const next: Specialty = created ? { ...created, isActive: true } : { id: 'local-specialty-' + Date.now(), name: input.name, description: input.description, iconName: input.iconName, icon: specialtyIcons[input.iconName] ?? Stethoscope, doctorsCount: 0, isActive: true };
  const current = getStored<Specialty[]>(localSpecialtiesKey) ?? [];
  if (!current.some((s) => s.name === next.name)) setStored(localSpecialtiesKey, [...current, next]);
  return next;
}

export async function deleteSpecialty(id: string | number): Promise<void> {
  if (!String(id).startsWith('local-')) { try { await requestJson('/api/specialties/' + id, { method: 'DELETE' }); } catch (e) { const m = e instanceof Error ? e.message : ''; if (!m.includes('لم نجد')) throw e; } }
  addDeletedId(deletedSpecialtiesKey, id);
  const current = getStored<Specialty[]>(localSpecialtiesKey) ?? [];
  setStored(localSpecialtiesKey, current.filter((s) => String(s.id) !== String(id)));
}

export async function createDoctor(input: CreateDoctorInput): Promise<Doctor> {
  const priceNumber = Number(String(input.price).replace(/[^0-9]/g, '')) || 500;
  const payload = await requestJson('/v1/doctors', { method: 'POST', body: JSON.stringify({ name: input.name, specialty: input.specialty, consultation_fee: priceNumber, phone: input.phone, bio: input.bio }) });
  const created = normalizeDoctor(payload, Date.now());
  const next: Doctor = created ? { ...created, phone: input.phone, bio: input.bio, status: 'Active' } : { id: 'local-doctor-' + Date.now(), name: input.name, specialty: input.specialty, availability: 'Appointments available', price: input.price, rating: 'New', image: fallbackImages[0], phone: input.phone, bio: input.bio, status: 'Active' };
  const current = getStored<Doctor[]>(localDoctorsKey) ?? [];
  if (!current.some((d) => d.name === next.name)) setStored(localDoctorsKey, [...current, next]);
  return next;
}

export async function deleteDoctor(id: string | number): Promise<void> {
  if (!String(id).startsWith('local-')) { try { await requestJson('/v1/doctors/' + id, { method: 'DELETE' }); } catch (e) { const m = e instanceof Error ? e.message : ''; if (!m.includes('لم نجد')) throw e; } }
  addDeletedId(deletedDoctorsKey, id);
  const current = getStored<Doctor[]>(localDoctorsKey) ?? [];
  setStored(localDoctorsKey, current.filter((d) => String(d.id) !== String(id)));
}

export async function getAppointments(): Promise<Appointment[]> {
  let doctorsMap = new Map<string, string>();
  try { const docs = await getDoctors(); doctorsMap = new Map(docs.map((d) => [String(d.id), d.name])); } catch { /* ignore */ }
  let payload: unknown = null;
  try { payload = await requestJson('/v1/appointments?limit=100&offset=0'); } catch { try { payload = await requestJson('/v1/appointments'); } catch { return []; } }
  const values = listFromPayload(payload).map((value, index) => {
    const item = asRecord(value);
    const doctorId = String(item.doctor_id ?? '');
    const doctorName = (typeof item.doctor_name === 'string' && item.doctor_name ? item.doctor_name : doctorsMap.get(doctorId) ?? String(item.doctor ?? 'Doctor'));
    const patientName = (typeof item.patient_name === 'string' && item.patient_name ? item.patient_name : String(item.patient ?? (item.patient_id ? 'Patient ' + String(item.patient_id).slice(0, 8) : 'Patient')));
    const patientPhone = typeof item.patient_phone === 'string' ? item.patient_phone : undefined;
    const confirmationCode = typeof item.confirmation_code === 'string' ? item.confirmation_code : undefined;
    return { id: typeof item.id === 'string' || typeof item.id === 'number' ? item.id : 'api-booking-' + index, patient: patientName, doctor: doctorName, date: String(item.start_at ?? item.date ?? 'Scheduled'), status: String(item.status ?? 'Pending'), patient_phone: patientPhone, confirmation_code: confirmationCode };
  });
  values.sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime());
  return values;
}

export async function transitionAppointment(id: string | number, status: string): Promise<void> {
  if (!String(id).startsWith('local-')) { await requestJson('/v1/appointments/' + id + '/transition', { method: 'POST', body: JSON.stringify({ target_status: status.toUpperCase() }) }); }
}

export function toCairoDateKey(d: Date): string { const y = d.getFullYear(); const m = String(d.getMonth() + 1).padStart(2, '0'); const day = String(d.getDate()).padStart(2, '0'); return `${y}-${m}-${day}`; }

export function normalizeSlot(raw: unknown): TimeSlot | null {
  const rec = asRecord(raw);
  const startRaw = typeof rec.start_at === 'string' ? rec.start_at : typeof rec.start === 'string' ? rec.start : '';
  const endRaw = typeof rec.end_at === 'string' ? rec.end_at : typeof rec.end === 'string' ? rec.end : '';
  if (!startRaw || !endRaw) return null;
  const start = new Date(startRaw);
  const end = new Date(endRaw);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return null;
  if (typeof rec.available === 'boolean' && rec.available === false) return null;
  if (typeof rec.is_available === 'boolean' && rec.is_available === false) return null;
  if (typeof rec.is_booked === 'boolean' && rec.is_booked === true) return null;
  if (typeof rec.status === 'string' && ['BOOKED', 'CANCELLED', 'UNAVAILABLE', 'BLOCKED'].includes(rec.status.toUpperCase())) return null;
  if (start.getTime() <= Date.now() + BOOKING_BUFFER_MIN * 60 * 1000) return null;
  const dateLabel = start.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: BOOKING_TIMEZONE });
  const timeLabel = start.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: BOOKING_TIMEZONE });
  const duration = Math.round((end.getTime() - start.getTime()) / 60000);
  return { start_at: start.toISOString(), end_at: end.toISOString(), label: `${dateLabel} · ${timeLabel} · ${duration} min`, dateLabel, timeLabel: `${timeLabel} · ${duration} min`, isAvailable: true };
}

export async function getDoctorSlots(doctorId: string, days = 14): Promise<TimeSlot[]> {
  if (!doctorId || String(doctorId).startsWith('local-')) return [];
  const all: TimeSlot[] = [];
  const seen = new Set<string>();
  const jobs: Promise<void>[] = [];
  for (let offset = 0; offset < days; offset++) {
    const d = new Date(); d.setDate(d.getDate() + offset);
    const target = toCairoDateKey(d);
    jobs.push((async () => {
      try {
        const res = await fetch(`/v1/appointments/public/slots?doctor_id=${encodeURIComponent(String(doctorId))}&target_date=${target}`);
        if (!res.ok) return;
        const json = await res.json() as unknown;
        for (const raw of listFromPayload(json)) {
          const slot = normalizeSlot(raw);
          if (slot && !seen.has(slot.start_at)) { seen.add(slot.start_at); all.push(slot); }
        }
      } catch { /* ignore day */ }
    })());
  }
  await Promise.all(jobs);
  all.sort((a, b) => new Date(a.start_at).getTime() - new Date(b.start_at).getTime());
  return all.slice(0, 60);
}

function frontendDayToBackend(day: number): number { return (day + 6) % 7; }
function backendDayToFrontend(day: number): number { return (day + 1) % 7; }

export async function saveDoctorWorkingHours(doctorId: string, hours: WorkingHoursInput[]): Promise<void> {
  const enabled = hours.filter((h) => h.enabled);
  for (const h of enabled) {
    await requestJson(`/v1/doctors/${doctorId}/schedules`, {
      method: 'POST',
      body: JSON.stringify({
        day_of_week: frontendDayToBackend(h.day),
        start_time: h.start + ':00',
        end_time: h.end + ':00',
        slot_minutes: 20,
        buffer_minutes: 5,
      }),
    });
  }
}

export async function getDoctorWorkingHours(doctorId: string): Promise<WorkingHoursInput[] | null> {
  const payload = await requestJson(`/v1/doctors/${doctorId}/schedules`);
  const list = listFromPayload(payload);
  if (list.length === 0) return null;
  return [0, 1, 2, 3, 4, 5, 6].map((day) => {
    const found = list.map((v) => asRecord(v)).find((r) => backendDayToFrontend(Number(r.day_of_week)) === day);
    if (!found) return { day, enabled: false, start: '09:00', end: '12:00' };
    return { day, enabled: true, start: String(found.start_time ?? '09:00').slice(0, 5), end: String(found.end_time ?? '12:00').slice(0, 5) };
  });
}

export async function blockDoctorSlot(doctorId: string, date: string, time: string, reason?: string): Promise<void> {
  const start = new Date(`${date}T${time}:00+00:00`);
  const end = new Date(start.getTime() + 20 * 60 * 1000);
  await requestJson(`/v1/doctors/${doctorId}/exceptions`, {
    method: 'POST',
    body: JSON.stringify({ kind: 'BLOCK', starts_at: start.toISOString(), ends_at: end.toISOString(), reason: reason || 'Blocked by admin' }),
  });
}

export async function publicBook(input: PublicBookingInput): Promise<PublicBookingResult> {
  // === بأكونت ولوجن - مفيش حجز من غير توكن ===
  if (!isLoggedIn()) {
    throw new Error('يجب تسجيل الدخول بحساب مريض أولاً لإتمام الحجز. سجل دخول أو اعمل أكونت جديد.');
  }
  const name = input.patient_name.trim();
  if (name.length < 2) throw new Error('من فضلك اكتب الاسم بالكامل.');
  const parts = name.split(/\s+/);
  const firstName = parts[0] ?? 'Patient';
  const lastName = parts.slice(1).join(' ') || undefined;
  const start = new Date(input.start_at);
  if (Number.isNaN(start.getTime())) throw new Error('من فضلك اختار معاد صحيح.');
  const end = input.end_at ? new Date(input.end_at) : new Date(start.getTime() + 20 * 60 * 1000);
  if (Number.isNaN(end.getTime())) throw new Error('من فضلك اختار معاد صحيح.');
  if (start.getTime() <= Date.now() + BOOKING_BUFFER_MIN * 60 * 1000) throw new Error('المعاد ده فات أو قرب أوي. من فضلك اختار معاد تاني.');
  const phoneE164 = normalizePhoneToE164(input.patient_phone);
  if (!phoneE164) throw new Error('من فضلك اكتب رقم موبايل مصري صحيح: 10 أرقام تبدأ بـ 1، مثال: 1072278954');
  const reason = (input.reason ?? '').trim();
  const reasonForVisit = reason.length >= 3 ? reason : 'General consultation';
  const email = (input.patient_email ?? '').trim() || undefined;
  if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new Error('من فضلك اكتب إيميل صحيح، أو سيبه فاضي.');
  const idempotencyKey = crypto.randomUUID();
  try {
    // بيروح لـ /my/book مش /public/book - والباك بياخد التوكن ويربط الحجز بـ user_id
    const payload = await requestJson('/v1/appointments/my/book', {
      method: 'POST',
      headers: { 'Idempotency-Key': idempotencyKey },
      body: JSON.stringify({ doctor_id: input.doctor_id, patient_first_name: firstName, patient_last_name: lastName, phone_e164: phoneE164, email, start_at: start.toISOString(), end_at: end.toISOString(), reason_for_visit: reasonForVisit }),
    });
    const item = asRecord(payload);
    return { id: String(item.appointment_id ?? item.id ?? ''), confirmation_code: String(item.confirmation_code ?? item.confirmationCode ?? ''), doctor_name: String(item.doctor_name ?? item.doctor ?? ''), specialty: typeof item.specialty === 'string' ? item.specialty : undefined, start_at: String(item.start_at ?? input.start_at), patient_name: input.patient_name, status: String(item.status ?? 'CONFIRMED') };
  } catch (e) {
    const msg = e instanceof Error ? e.message : '';
    if (msg.includes('جلستك انتهت') || msg.includes('يجب تسجيل الدخول')) throw new Error('يجب تسجيل الدخول بحساب مريض أولاً لإتمام الحجز.');
    if (msg.includes('SLOT_UNAVAILABLE') || msg.includes('مش من مواعيد')) throw new Error('عذراً، المعاد ده مش من مواعيد الدكتور في الباك. اختار معاد من اللي ظاهرين بس.');
    if (msg.includes('اتحجز')) throw new Error('عذراً، المعاد ده اتحجز من ثواني من مريض تاني. اختار معاد تاني.');
    throw e;
  }
}