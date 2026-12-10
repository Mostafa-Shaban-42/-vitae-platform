import { useState } from 'react';
import { CalendarClock, MapPin, RotateCw, X } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useLanguage } from '@/context/LanguageContext';
import type { PatientAppointment } from './types';

type UpcomingAppointmentsProps = { appointments: PatientAppointment[]; isMock: boolean };

export default function UpcomingAppointments({ appointments, isMock }: UpcomingAppointmentsProps) {
  const { t, lang } = useLanguage();
  const [cancelledIds, setCancelledIds] = useState<string[]>([]);
  const upcoming = appointments.filter((appointment) => !cancelledIds.includes(appointment.id) && !['CANCELLED', 'COMPLETED', 'NO_SHOW'].includes(appointment.status.toUpperCase()));
  const cancel = (appointment: PatientAppointment): void => {
    if (isMock) setCancelledIds((current) => [...current, appointment.id]);
    else window.alert(t('Please contact the clinic to cancel this appointment.'));
  };

  return <section className="journey-panel appointments-panel" aria-labelledby="upcoming-appointments-title">
    <div className="journey-section-heading"><div><p className="eyebrow">{t('Your next step')}</p><h2 id="upcoming-appointments-title">{t('Upcoming appointments')}</h2></div>{isMock && <span className="journey-demo-label">{t('Sample data')}</span>}</div>
    {upcoming.length ? <div className="upcoming-appointment-list">{upcoming.map((appointment) => <article className="upcoming-appointment-card" key={appointment.id}>
      <div className="appointment-date-block"><CalendarClock size={18} /><time>{new Date(appointment.date).toLocaleDateString(lang === 'ar' ? 'ar-EG' : 'en', { weekday: 'short', day: 'numeric', month: 'short' })}</time><strong>{new Date(appointment.date).toLocaleTimeString(lang === 'ar' ? 'ar-EG' : 'en', { hour: '2-digit', minute: '2-digit' })}</strong></div>
      <div className="appointment-details"><strong>{appointment.doctor}</strong><span>{appointment.specialty}</span><small><MapPin size={13} />{appointment.location}</small></div>
      <div className="appointment-actions"><button className="appointment-cancel" onClick={() => cancel(appointment)}><X size={15} />{t('Cancel')}</button><Link to="/booking" className="appointment-reschedule"><RotateCw size={15} />{t('Reschedule')}</Link></div>
    </article>)}</div> : <div className="appointments-empty"><CalendarClock size={25} /><p>{t('No upcoming appointments')}</p><Link className="button button-dark" to="/booking">{t('Book now')}</Link></div>}
  </section>;
}