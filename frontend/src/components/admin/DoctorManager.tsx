import { FormEvent, useEffect, useMemo, useState } from 'react';
import { Check, Clock3, Pencil, Plus, Star, Trash2, Upload, X } from 'lucide-react';
import { demoDoctors, type Doctor } from '@/data/vitae';
import { useLanguage } from '@/context/LanguageContext';
import { api, type AdminDoctorAnalyticsOverview } from '@/services/api/client';
import type { DoctorPerformance } from './types';

type Specialty = { id: string; name_en: string; name_ar?: string | null };
type Branch = { id: string; name: string; city?: string };
type DoctorFormValues = { name: string; email: string; phone: string; specialtyId: string; branchId: string; license: string; fee: string; bio: string; start: string; end: string; days: number[] };
const emptyValues: DoctorFormValues = { name: '', email: '', phone: '', specialtyId: '', branchId: '', license: '', fee: '', bio: '', start: '09:00', end: '17:00', days: [0, 1, 2, 3, 4] };
const weekdayLabels = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

const sampleDoctors: DoctorPerformance[] = demoDoctors.slice(0, 6).map((doctor, index) => ({
  ...doctor,
  appointmentCount: [28, 24, 21, 17, 15, 12][index],
  active: true,
}));

export default function DoctorManager() {
  const { t, lang } = useLanguage();
  const [doctors, setDoctors] = useState<DoctorPerformance[]>([]);
  const [specialties, setSpecialties] = useState<Specialty[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [isMock, setIsMock] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<DoctorPerformance | null>(null);
  const [values, setValues] = useState<DoctorFormValues>(emptyValues);
  const [photoPreview, setPhotoPreview] = useState('');
  const [saving, setSaving] = useState(false);

  const loadDoctors = async (): Promise<void> => {
    setLoading(true);
    setError('');
    try {
      const [doctorRows, metrics] = await Promise.all([api.listStaffDoctors(), api.getAdminDoctorAnalytics()]);
      const counts = new Map(metrics.data.map((item) => [item.doctor_id, item.appointments]));
      setDoctors(doctorRows.map((doctor) => ({ ...doctor, appointmentCount: counts.get(doctor.id) ?? 0, active: true })));
      setIsMock(false);
    } catch {
      setDoctors(sampleDoctors);
      setIsMock(true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    Promise.all([api.listStaffSpecialties().catch(() => api.listSpecialties()), api.listStaffBranches().catch(() => api.listBranches())]).then(([nextSpecialties, nextBranches]) => {
      if (!active) return;
      setSpecialties(nextSpecialties);
      setBranches(nextBranches);
    });
    void loadDoctors();
    return () => { active = false; };
  }, []);

  const sortedDoctors = useMemo(() => [...doctors].sort((a, b) => b.appointmentCount - a.appointmentCount), [doctors]);
  const updateValue = (field: keyof DoctorFormValues, value: string): void => setValues((current) => ({ ...current, [field]: value }));
  const toggleDay = (day: number): void => setValues((current) => ({ ...current, days: current.days.includes(day) ? current.days.filter((item) => item !== day) : [...current.days, day].sort() }));

  const openNewDoctor = (): void => {
    setEditing(null);
    setValues({ ...emptyValues, branchId: branches[0]?.id ?? '', specialtyId: specialties[0]?.id ?? '' });
    setPhotoPreview('');
    setShowForm(true);
  };
  const openEdit = (doctor: DoctorPerformance): void => {
    setEditing(doctor);
    setValues({ ...emptyValues, name: doctor.name, specialtyId: doctor.specialtyId ?? '', branchId: doctor.branchId ?? '', fee: String(doctor.consultationFee ?? ''), bio: doctor.bio });
    setPhotoPreview(doctor.photoUrl ?? '');
    setShowForm(true);
  };

  const saveDoctor = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      if (editing) {
        if (isMock) {
          setDoctors((current) => current.map((doctor) => doctor.id === editing.id ? { ...doctor, consultationFee: Number(values.fee) } : doctor));
        } else {
          await api.updateDoctor(editing.id, { consultation_fee: Number(values.fee) });
          if (values.days.length && values.start && values.end) {
            await Promise.all(values.days.map((day) => api.addDoctorSchedule(editing.id, { day_of_week: day, start_time: values.start, end_time: values.end, slot_minutes: 20, buffer_minutes: 0 })));
          }
          await loadDoctors();
        }
        setNotice(t('Doctor details updated.'));
      } else if (isMock) {
        const specialty = specialties.find((item) => item.id === values.specialtyId)?.name_en || 'Internal Medicine';
        const nextDoctor: DoctorPerformance = { ...demoDoctors[0], id: `sample-new-${Date.now()}`, name: values.name, specialty, specialtyId: values.specialtyId, branch: branches.find((item) => item.id === values.branchId)?.name || 'VITA clinic', branchId: values.branchId, consultationFee: Number(values.fee), bio: values.bio, photoUrl: photoPreview || undefined, appointmentCount: 0, active: true };
        setDoctors((current) => [nextDoctor, ...current]);
        setNotice(t('A new story joined VITA.'));
      } else {
        if (!values.days.length) throw new Error(t('Choose at least one clinic weekday.'));
        await api.onboardDoctor({
          full_name: values.name,
          email: values.email,
          branch_id: values.branchId,
          specialty_id: values.specialtyId,
          license_number: values.license,
          bio: values.bio,
          languages: ['en', 'ar'],
          consultation_fee: Number(values.fee),
          follow_up_fee: Math.round(Number(values.fee) * 0.5),
          default_slot_minutes: 20,
          schedules: values.days.map((day_of_week) => ({ day_of_week, start_time: values.start, end_time: values.end, slot_minutes: 20, buffer_minutes: 0 })),
        });
        await loadDoctors();
        setNotice(t('A new story joined VITA.'));
      }
      setShowForm(false);
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : t('Doctor details could not be saved.'));
    } finally {
      setSaving(false);
    }
  };

  const removeDoctor = async (doctor: DoctorPerformance): Promise<void> => {
    if (!window.confirm(t('Are you sure you want to say goodbye to our doctor?'))) return;
    try {
      if (!isMock) await api.deleteDoctor(doctor.id);
      setDoctors((current) => current.filter((item) => item.id !== doctor.id));
      setNotice(t('Doctor removed from the directory.'));
    } catch {
      setError(t('Doctor could not be removed.'));
    }
  };

  return <section className="admin-panel doctor-manager" id="admin-doctors">
    <div className="admin-section-heading"><div><p className="admin-eyebrow">{t('The people behind every story')}</p><h2>{t('Our heroes, the doctors')}</h2><p>{t('These are the people making the good stories possible.')}</p></div><button className="admin-primary-button" type="button" onClick={openNewDoctor}><Plus size={17} />{t('Add a doctor')}</button></div>
    {isMock && <p className="admin-sample-label">{t('Sample data')}</p>}
    {notice && <p className="admin-notice" role="status"><Check size={16} />{notice}</p>}
    {error && <p className="admin-error" role="alert">{error}</p>}
    <div className="admin-table-scroll"><table className="admin-table"><thead><tr><th>{t('Doctor')}</th><th>{t('Specialty')}</th><th>{t('Consultation fee')}</th><th>{t('Rating')}</th><th>{t('Appointments')}</th><th>{t('Status')}</th><th>{t('Actions')}</th></tr></thead><tbody>
      {loading ? <tr><td colSpan={7}>{t('Loading doctors')}</td></tr> : sortedDoctors.map((doctor) => <tr key={doctor.id}><td><div className="admin-doctor-cell"><img src={doctor.photoUrl || `https://i.pravatar.cc/80?u=${encodeURIComponent(doctor.id)}`} alt="" /><span><strong>{doctor.name}</strong><small>{doctor.branch}</small></span></div></td><td>{t(doctor.specialty)}</td><td>{doctor.consultationFee ? `${doctor.consultationFee.toLocaleString(lang === 'ar' ? 'ar-EG' : 'en')} EGP` : '—'}</td><td><span className="admin-rating"><Star size={14} fill="currentColor" />{doctor.rating?.toFixed(1) ?? '—'}</span></td><td>{doctor.appointmentCount}</td><td><span className="admin-doctor-status"><i />{t('Active')}</span></td><td><div className="admin-row-actions"><button type="button" title={t('Edit doctor')} aria-label={t('Edit doctor')} onClick={() => openEdit(doctor)}><Pencil size={15} /></button><button type="button" title={t('Remove doctor')} aria-label={t('Remove doctor')} onClick={() => void removeDoctor(doctor)}><Trash2 size={15} /></button></div></td></tr>)}
      {!loading && !doctors.length && <tr><td colSpan={7}>{t('No doctors are available.')}</td></tr>}
    </tbody></table></div>
    {showForm && <div className="admin-modal-backdrop" role="presentation" onClick={(event) => { if (event.target === event.currentTarget) setShowForm(false); }}><section className="admin-doctor-modal" role="dialog" aria-modal="true" aria-labelledby="doctor-modal-title"><header><div><p className="admin-eyebrow">{editing ? t('A new chapter') : t('Welcome to VITA')}</p><h3 id="doctor-modal-title">{editing ? t('Edit doctor details') : t('Welcome, new VITA hero')}</h3></div><button type="button" className="admin-icon-button" onClick={() => setShowForm(false)} aria-label={t('Close')}><X size={18} /></button></header>
      <form onSubmit={saveDoctor}><div className="admin-doctor-form-grid">
        <label>{t('Doctor name')}<input required minLength={2} value={values.name} onChange={(event) => updateValue('name', event.target.value)} disabled={!!editing} /></label>
        {!editing && <label>{t('Work email')}<input type="email" required value={values.email} onChange={(event) => updateValue('email', event.target.value)} /></label>}
        {!editing && <label>{t('Specialty')}<select required value={values.specialtyId} onChange={(event) => updateValue('specialtyId', event.target.value)}><option value="">{t('Select a specialty')}</option>{specialties.map((item) => <option value={item.id} key={item.id}>{lang === 'ar' ? item.name_ar || item.name_en : item.name_en}</option>)}</select></label>}
        {!editing && <label>{t('Clinic')}<select required value={values.branchId} onChange={(event) => updateValue('branchId', event.target.value)}><option value="">{t('Select a location')}</option>{branches.map((item) => <option value={item.id} key={item.id}>{item.name}{item.city ? ` · ${item.city}` : ''}</option>)}</select></label>}
        {!editing && <label>{t('Medical license number')}<input required minLength={3} value={values.license} onChange={(event) => updateValue('license', event.target.value)} /></label>}
        {!editing && <label>{t('Phone number')}<input type="tel" value={values.phone} onChange={(event) => updateValue('phone', event.target.value)} /></label>}
        <label>{t('Consultation fee')}<input required type="number" min="0" step="1" value={values.fee} onChange={(event) => updateValue('fee', event.target.value)} /></label>
        <label>{t('Portrait preview')}<span className="admin-file-input"><Upload size={15} /><input type="file" accept="image/*" onChange={(event) => { const file = event.target.files?.[0]; setPhotoPreview(file ? URL.createObjectURL(file) : ''); }} /></span><small>{t('Portrait preview only; the doctor API has no image upload.')}</small></label>
        <label className="admin-form-wide">{t('Tell us your story')}<textarea rows={3} value={values.bio} onChange={(event) => updateValue('bio', event.target.value)} placeholder={t('A short professional introduction')} /></label>
        <div className="admin-form-wide admin-schedule-editor"><span>{t('Working days')}</span><div className="admin-weekdays">{weekdayLabels.map((label, index) => <label key={label} className={values.days.includes(index) ? 'selected' : ''}><input type="checkbox" checked={values.days.includes(index)} onChange={() => toggleDay(index)} />{t(label)}</label>)}</div><div className="admin-hours-row"><Clock3 size={15} /><label>{t('From')}<input type="time" required value={values.start} onChange={(event) => updateValue('start', event.target.value)} /></label><label>{t('Until')}<input type="time" required value={values.end} onChange={(event) => updateValue('end', event.target.value)} /></label></div></div>
      </div><footer><button type="button" className="admin-quiet-button" onClick={() => setShowForm(false)}>{t('Cancel')}</button><button type="submit" className="admin-primary-button" disabled={saving}>{saving ? t('Saving') : t(editing ? 'Save changes' : 'Welcome our new doctor')}</button></footer></form>
    </section></div>}
  </section>;
}