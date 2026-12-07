import { useEffect, useMemo, useState } from 'react';
import { z } from 'zod';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { ArrowLeft, ArrowRight, Check, Clock3, LoaderCircle, MessageCircle, ShieldCheck } from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '@/services/api/client';
import { useLanguage } from '@/context/LanguageContext';
import type { Doctor } from '@/data/vitae';

const createBookingSchema = (t: (text: string) => string) => z.object({
  specialtyId: z.string().min(1, t('Please choose a specialty.')),
  doctorId: z.string().min(1, t('Please choose a doctor.')),
  date: z.string().min(1, t('Please choose a date.')),
  slot: z.string().min(1, t('Please choose a time.')),
  fullName: z.string().trim().min(2, t('Please enter your name.')),
  phone: z.string().regex(/^\+[1-9]\d{7,14}$/, t('Please enter a valid phone number.')),
});

type BookingValues = z.infer<ReturnType<typeof createBookingSchema>>;
type Slot = { start_at: string; end_at: string; available: boolean };
type Specialty = { id: string; name_en: string; name_ar?: string | null };
type BookingConfirmation = { number: string; doctor: Doctor; date: string; time: string; clinic: string; price?: number; demo?: boolean };

const getNextDates = (startDate: string): string[] => {
  const start = new Date(startDate + 'T00:00:00.000Z');
  return Array.from({ length: 7 }, (_, index) => {
    const date = new Date(start);
    date.setUTCDate(start.getUTCDate() + index);
    return date.toISOString().slice(0, 10);
  });
};

const formatTime = (value: string, lang: string): string => {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleTimeString(lang === 'ar' ? 'ar-EG' : 'en-EG', { hour: '2-digit', minute: '2-digit' });
};

const formatPrice = (value: number | undefined, lang: string, t: (text: string) => string): string => value === undefined || !Number.isFinite(value)
  ? t('Price unavailable')
  : new Intl.NumberFormat(lang === 'ar' ? 'ar-EG' : 'en-EG', { style: 'currency', currency: 'EGP', maximumFractionDigits: 0 }).format(value);

export default function Booking() {
  const { t, lang } = useLanguage();
  const [searchParams] = useSearchParams();
  const linkedDoctorId = searchParams.get('doctor');
  const steps = [t('Choose specialty'), t('Choose doctor'), t('Date & time'), t('Your details')];
  const [step, setStep] = useState(0);
  const [specialties, setSpecialties] = useState<Specialty[]>([]);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [nextTimes, setNextTimes] = useState<Record<string, string>>({});
  const [weeklySlots, setWeeklySlots] = useState<Record<string, Slot[]>>({});
  const [loadingSpecialties, setLoadingSpecialties] = useState(true);
  const [loadingDoctors, setLoadingDoctors] = useState(false);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [confirmation, setConfirmation] = useState<BookingConfirmation | null>(null);
  const [submissionError, setSubmissionError] = useState<string | null>(null);
  const { register, handleSubmit, setValue, watch, trigger, formState: { errors } } = useForm<BookingValues>({
    resolver: zodResolver(createBookingSchema(t)),
    defaultValues: { specialtyId: '', doctorId: '', date: api.getToday(), slot: '', fullName: '', phone: '' },
  });
  const specialtyId = watch('specialtyId');
  const doctorId = watch('doctorId');
  const date = watch('date');
  const selectedSlot = watch('slot');
  const dateOptions = useMemo(() => getNextDates(api.getToday()), []);
  const slots = weeklySlots[date] ?? [];

  useEffect(() => {
    if (!linkedDoctorId) return;
    let active = true;
    api.getPublicDoctor(linkedDoctorId).then((doctor) => {
      if (active && doctor?.specialtyId) {
        setValue('specialtyId', doctor.specialtyId, { shouldValidate: true });
        setStep(1);
      }
    });
    return () => { active = false; };
  }, [linkedDoctorId, setValue]);

  useEffect(() => {
    api.listSpecialties().then(setSpecialties).finally(() => setLoadingSpecialties(false));
  }, []);

  useEffect(() => {
    if (!specialtyId) {
      setDoctors([]);
      setNextTimes({});
      return;
    }
    let active = true;
    setLoadingDoctors(true);
    api.listDoctors(specialtyId).then((result) => {
      if (active) {
        setDoctors(result);
        if (linkedDoctorId && result.some((doctor) => doctor.id === linkedDoctorId)) {
          setValue('doctorId', linkedDoctorId, { shouldValidate: true });
          setStep(2);
        }
      }
    }).finally(() => {
      if (active) setLoadingDoctors(false);
    });
    return () => { active = false; };
  }, [specialtyId, linkedDoctorId, setValue]);

  useEffect(() => {
    if (!doctors.length) {
      setNextTimes({});
      return;
    }
    let active = true;
    const today = api.getToday();
    Promise.all(doctors.map(async (doctor) => {
      const available = await api.listSlots(doctor.id, today);
      return [doctor.id, available[0]?.start_at ?? ''] as const;
    })).then((entries) => {
      if (active) setNextTimes(Object.fromEntries(entries));
    });
    return () => { active = false; };
  }, [doctors]);

  useEffect(() => {
    setValue('slot', '');
    setWeeklySlots({});
    if (!doctorId) {
      setLoadingSlots(false);
      return;
    }
    let active = true;
    setLoadingSlots(true);
    Promise.all(dateOptions.map(async (targetDate) => [targetDate, await api.listSlots(doctorId, targetDate, true)] as const)).then((entries) => {
      if (active) setWeeklySlots(Object.fromEntries(entries));
    }).finally(() => {
      if (active) setLoadingSlots(false);
    });
    return () => { active = false; };
  }, [doctorId, dateOptions, setValue]);

  const selectedSpecialty = useMemo(() => specialties.find((specialty) => specialty.id === specialtyId), [specialties, specialtyId]);
  const selectedDoctor = useMemo(() => doctors.find((doctor) => doctor.id === doctorId), [doctors, doctorId]);
  const selectSpecialty = (specialty: Specialty): void => {
    setValue('specialtyId', specialty.id, { shouldValidate: true });
    setValue('doctorId', '', { shouldValidate: false });
    setValue('slot', '');
    setStep(1);
  };
  const selectDoctor = (doctor: Doctor): void => {
    setValue('doctorId', doctor.id, { shouldValidate: true });
    setValue('date', api.getToday());
    setStep(2);
  };
  const continueToDetails = async (): Promise<void> => {
    const chosenSlot = slots.find((slot) => slot.start_at === selectedSlot && slot.available);
    if (!chosenSlot) {
      setValue('slot', '', { shouldValidate: true });
      await trigger(['date', 'slot']);
      return;
    }
    if (await trigger(['date', 'slot'])) setStep(3);
  };

  const submit = async (values: BookingValues): Promise<void> => {
    setSubmitting(true);
    setSubmissionError(null);
    const selected = slots.find((slot) => slot.start_at === values.slot && slot.available);
    if (!selected || !selectedDoctor) {
      setSubmissionError(t('This time is no longer available. Choose another time.'));
      setStep(2);
      setSubmitting(false);
      return;
    }
    const [firstName, ...lastNameParts] = values.fullName.trim().split(/\s+/);
    try {
      const result = await api.bookAppointment({
        doctor_id: values.doctorId,
        start_at: values.slot,
        end_at: selected?.end_at,
        source: 'WEB',
        patient: { first_name: firstName, last_name: lastNameParts.join(' ') || undefined, phone_e164: values.phone },
      });
      setConfirmation({
        number: result.confirmation_code || result.id,
        doctor: selectedDoctor,
        date: values.date,
        time: formatTime(values.slot, lang),
        clinic: selectedDoctor.branch,
        price: selectedDoctor.consultationFee,
        demo: result.demo,
      });
    } catch (error) {
      setSubmissionError(error instanceof Error ? error.message : t('The appointment could not be created. Please try again.'));
    } finally {
      setSubmitting(false);
    }
  };

  if (confirmation) {
    const message = `${t('Booking confirmed')} ${confirmation.number}\n${t(confirmation.doctor.name)} · ${confirmation.date} · ${confirmation.time}\n${t(confirmation.clinic)} · ${formatPrice(confirmation.price, lang, t)}`;
    return <div className="booking-success page-width">
      <div className="success-mark"><Check size={32} /></div>
      <p className="eyebrow">{t('Booking confirmed')}</p>
      <h1>{t('Booking confirmed')}</h1>
      <p>{t('Booking number')}: <strong>{confirmation.number}</strong></p>
      <div className="booking-confirmation-details">
        <strong>{t(confirmation.doctor.name)}</strong>
        <span>{t(confirmation.doctor.specialty)}</span>
        <span>{confirmation.date} · {confirmation.time}</span>
        <span>{t(confirmation.clinic)}</span>
        <strong>{t('Total price')}: {formatPrice(confirmation.price, lang, t)}</strong>
      </div>
      {confirmation.demo && <p className="booking-demo-note">{t('Demo booking only. It was not sent to the clinic.')}</p>}
      <div className="booking-confirmation-actions">
        <a className="button button-dark" href={'https://wa.me/?text=' + encodeURIComponent(message)} target="_blank" rel="noreferrer"><MessageCircle size={18} /> {t('Share via WhatsApp')}</a>
        <Link to="/" className="text-link">{t('Return to VITA')} <ArrowRight size={17} /></Link>
      </div>
    </div>;
  }

  return <div className="booking-page page-width">
    <div className="booking-heading"><p className="eyebrow">{t('Book an appointment')}</p><h1>{t('Book your appointment')}</h1></div>
    <div className="booking-layout">
      <aside className="booking-aside">
        <ol className="booking-steps" aria-label={t('Booking progress')}>
          {steps.map((label, index) => <li className={'booking-step ' + (index === step ? 'current' : '') + (index < step ? 'complete' : '')} key={label} aria-current={index === step ? 'step' : undefined}>
            <span>{index + 1}</span><small>{label}</small>
          </li>)}
        </ol>
        <div className="booking-trust"><ShieldCheck size={19} /><p>{t('Your details are handled securely and used only to arrange your appointment.')}</p></div>
      </aside>
      <form className="booking-form" onSubmit={handleSubmit(submit)} noValidate>
        {step === 0 && <div className="form-step">
          <h2>{t('Choose specialty')}</h2>
          {loadingSpecialties ? <div className="loading-state" role="status"><LoaderCircle className="spin" size={20} /> {t('Loading specialties')}</div> : specialties.length ? <div className="booking-specialty-grid">
            {specialties.map((specialty) => <button type="button" className="booking-specialty" key={specialty.id} onClick={() => selectSpecialty(specialty)}>
              <span>{t(specialty.name_en)}</span>{specialty.name_ar && <span lang="ar" dir="rtl">{specialty.name_ar}</span>}
            </button>)}
          </div> : <p className="booking-empty" role="status">{t('No specialties available right now.')}</p>}
          {errors.specialtyId && <p className="form-error" role="alert">{errors.specialtyId.message}</p>}
        </div>}

        {step === 1 && <div className="form-step">
          <div className="booking-step-heading"><button type="button" className="back-button" onClick={() => setStep(0)}><ArrowLeft size={17} /> {t('Back')}</button><h2>{t('Choose doctor')}</h2><p>{t(selectedSpecialty?.name_en || '')}</p></div>
          {loadingDoctors ? <div className="loading-state" role="status"><LoaderCircle className="spin" size={20} /> {t('Loading doctors')}</div> : doctors.length ? <div className="booking-doctor-list">
            {doctors.map((doctor) => <button type="button" className="booking-doctor" key={doctor.id} onClick={() => selectDoctor(doctor)}>
              <span className="booking-doctor-photo" aria-hidden="true">{doctor.initials}</span>
              <span className="booking-doctor-info"><strong>{t(doctor.name)}</strong><span>{t(doctor.specialty)}</span><span>{doctor.branch && t(doctor.branch)}</span></span>
              <span className="booking-doctor-meta"><strong>{formatPrice(doctor.consultationFee, lang, t)}</strong><span>{nextTimes[doctor.id] ? t('Next available') + ': ' + formatTime(nextTimes[doctor.id], lang) : t('No time available today')}</span></span>
            </button>)}
          </div> : <p className="booking-empty" role="status">{t('No doctors available for this specialty.')}</p>}
          {errors.doctorId && <p className="form-error" role="alert">{errors.doctorId.message}</p>}
        </div>}

        {step === 2 && <div className="form-step">
          <div className="booking-step-heading"><button type="button" className="back-button" onClick={() => setStep(1)}><ArrowLeft size={17} /> {t('Back')}</button><h2>{t('Date & time')}</h2><p>{selectedDoctor && t(selectedDoctor.name)}</p></div>
          <div className="booking-date-picker" role="group" aria-label={t('Choose date')}>
            {dateOptions.map((option) => {
              const daySlots = weeklySlots[option] ?? [];
              const freeCount = daySlots.filter((slot) => slot.available).length;
              const dateValue = new Date(option + 'T12:00:00Z');
              const weekday = dateValue.toLocaleDateString(lang === 'ar' ? 'ar-EG' : 'en-EG', { weekday: 'short' });
              const dayNumber = dateValue.toLocaleDateString(lang === 'ar' ? 'ar-EG' : 'en-EG', { day: 'numeric' });
              return <button type="button" className={date === option ? 'booking-date selected' : 'booking-date'} key={option} aria-pressed={date === option} onClick={() => setValue('date', option, { shouldValidate: true })}>
                <span>{option === api.getToday() ? t('Today') : weekday}</span><strong>{dayNumber}</strong><small>{loadingSlots ? t('Loading times') : freeCount ? `${freeCount} ${t('available')}` : daySlots.length ? t('Fully booked') : t('No times')}</small>
              </button>;
            })}
          </div>
          <div className="slot-header"><span>{t('Available times')}</span><span><Clock3 size={16} /> {t('Cairo time')}</span></div>
          <div className="slot-grid" aria-live="polite">
            {loadingSlots ? <div className="loading-state" role="status"><LoaderCircle className="spin" size={20} /> {t('Loading times')}</div> : slots.length ? slots.map((slot) => <button type="button" key={slot.start_at} disabled={!slot.available} className={(selectedSlot === slot.start_at ? 'slot selected ' : 'slot ') + (slot.available ? '' : 'slot-unavailable')} aria-pressed={selectedSlot === slot.start_at} onClick={() => slot.available && setValue('slot', slot.start_at, { shouldValidate: true })}>{formatTime(slot.start_at, lang)}{!slot.available && <span>{t('Booked')}</span>}</button>) : <p className="booking-empty">{t('No available times for this date.')}</p>}
          </div>
          {errors.date && <p className="form-error" role="alert">{errors.date.message}</p>}
          {errors.slot && <p className="form-error" role="alert">{errors.slot.message}</p>}
          <div className="booking-actions"><button type="button" className="back-button" onClick={() => setStep(1)}><ArrowLeft size={17} /> {t('Back')}</button><button type="button" className="button button-dark" onClick={continueToDetails}>{t('Continue')} <ArrowRight size={17} /></button></div>
        </div>}

        {step === 3 && <div className="form-step">
          <div className="booking-step-heading"><button type="button" className="back-button" onClick={() => setStep(2)}><ArrowLeft size={17} /> {t('Back')}</button><h2>{t('Your details')}</h2></div>
          <label>{t('Full name')}<input autoComplete="name" {...register('fullName')} aria-invalid={Boolean(errors.fullName)} />{errors.fullName && <span className="form-error" role="alert">{errors.fullName.message}</span>}</label>
          <label>{t('Phone number')}<input type="tel" inputMode="tel" autoComplete="tel" placeholder="+20 10 1234 5678" {...register('phone')} aria-invalid={Boolean(errors.phone)} />{errors.phone && <span className="form-error" role="alert">{errors.phone.message}</span>}</label>
          <div className="booking-summary">
            <span>{selectedDoctor && t(selectedDoctor.name)}</span>
            <span>{date}</span>
            <span>{selectedSlot && formatTime(selectedSlot, lang)}</span>
            <strong>{t('Total price')}: {formatPrice(selectedDoctor?.consultationFee, lang, t)}</strong>
          </div>
          {submissionError && <p className="form-error" role="alert">{submissionError}</p>}
          <div className="booking-actions"><button type="button" className="back-button" onClick={() => setStep(2)}><ArrowLeft size={17} /> {t('Back')}</button><button type="submit" className="button button-dark" disabled={submitting}>{submitting ? <><LoaderCircle className="spin" size={17} /> {t('Confirming booking')}</> : <>{t('Confirm booking')} <Check size={17} /></>}</button></div>
        </div>}
      </form>
    </div>
  </div>;
}
