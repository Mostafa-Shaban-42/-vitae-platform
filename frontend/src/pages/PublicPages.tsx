import { useEffect, useMemo, useState } from 'react';
import { ArrowRight, CalendarDays, Clock3, MapPin, Search, ShieldCheck, Star } from 'lucide-react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { chapterImages, demoDoctors, images, insights, matchesDoctorSearch, services, type Doctor, type Service } from '@/data/vitae';
import { api } from '@/services/api/client';
import { useLanguage } from '@/context/LanguageContext';

function PageHero({ eyebrow, title, intro, image }: { eyebrow: string; title: string; intro: string; image?: string }) {
  const { t } = useLanguage();
  return <section className="page-hero page-width"><div><p className="eyebrow">{t(eyebrow)}</p><h1>{t(title)}</h1><p className="page-hero-intro">{t(intro)}</p></div>{image && <div className="page-hero-image image-frame"><img src={image} alt="" /></div>}</section>;
}

export function EditorialPage({ kind }: { kind: string }) {
  const { t } = useLanguage();
  const content: Record<string, { eyebrow: string; title: string; intro: string; image: string; body: string[]; points: string[] }> = {
    about: { eyebrow: 'Our story', title: 'A healthier future should feel more human.', intro: 'VITA exists to bring science and care back into the same conversation.', image: chapterImages.about, body: ['Medicine has always been about people. The tests, treatments and technologies matter deeply — but they only become meaningful when they help someone feel more able to live their life.', 'We are building a different kind of health experience: rigorous without being cold, personal without losing precision, and ambitious about the years ahead.'], points: ['Curiosity without ego', 'Precision without distance', 'Care without compromise'] },
    philosophy: { eyebrow: 'Our philosophy', title: 'The future of health is richer, clearer and more human.', intro: 'We believe a better tomorrow begins with a better relationship with today.', image: chapterImages.philosophy, body: ['Our work is grounded in a simple idea: health is not a problem to solve once. It is a living relationship that deserves attention, context and time.', 'That means listening closely, making complexity clear and using the best tools available without losing sight of the person in front of us.'], points: ['Start with the whole person', 'Make every decision understandable', 'Leave more room for living'] },
    science: { eyebrow: 'Science & responsibility', title: 'The most useful intelligence still needs a human voice.', intro: 'We use science to see more clearly — and humanity to decide what matters.', image: chapterImages.science, body: ['VITA brings together advanced diagnostics, longitudinal insight and responsible artificial intelligence. Every tool has a role, but none replaces clinical judgement or the patient’s own perspective.', 'Our human-in-the-loop approach means technology helps our teams notice patterns, ask better questions and spend more time where it matters most.'], points: ['Clinician-led interpretation', 'Transparent, reviewable insight', 'Privacy as a design principle'] },
    'patient-experience': { eyebrow: 'The VITA experience', title: 'Care that stays with you.', intro: 'From the first question to the details that follow, our teams make space for context, comfort and the person behind every appointment.', image: chapterImages.patientExperience, body: ['A visit should not feel like a hand-off between systems. Our teams create a continuous thread from the first welcome to the next considered step.', 'Quiet environments, clear communication and thoughtful coordination are not extras. They are how we make advanced medicine feel more human.'], points: ['A calm first welcome', 'One connected care journey', 'Clarity at every step'] },
    facilities: { eyebrow: 'Our spaces', title: 'A place to feel looked after.', intro: 'Our clinics are designed around light, privacy and the unhurried rhythm of good care.', image: chapterImages.facilities, body: ['VITA spaces are intentionally warm. Natural textures, soft daylight and a sense of quiet create an environment where conversations can take their time.', 'Each location is connected by the same promise: the surroundings should help you feel more present, more comfortable and more able to ask what you need to ask.'], points: ['Cairo Clinic', 'Spaces for quiet attention', 'Designed around your comfort'] },
    contact: { eyebrow: 'Come closer', title: 'We are here to begin a conversation.', intro: 'Tell us what you are looking for and our concierge team will guide the next step.', image: chapterImages.contact, body: ['Whether you are exploring a question, looking for a specialist or arranging care for someone close to you, our team is ready to listen.', 'Reach us through the details below or begin with a consultation request online.'], points: ['care@vita.eg', '+20 2 0000 0000', 'مدينة نصر - القاهرة'] },
    privacy: { eyebrow: 'Your trust matters', title: 'Privacy, with clarity.', intro: 'Your information deserves the same care as your health.', image: images.sanctuary, body: ['This demo experience presents a concise overview of how VITA approaches privacy. The final published version should replace this content with approved legal policy language.', 'We design for thoughtful access, clear consent and responsible handling of sensitive information.'], points: ['Clear consent', 'Purposeful access', 'Responsible technology'] },
    terms: { eyebrow: 'The essentials', title: 'Terms of use.', intro: 'A clear relationship begins with clear expectations.', image: images.arch, body: ['This demo experience presents a concise overview of VITA terms. The final published version should replace this content with approved legal language.', 'Please contact the VITA team if you have questions about any part of your care or use of this experience.'], points: ['Use the service thoughtfully', 'Ask when something is unclear', 'Keep your information current'] },
  };
  const page = content[kind] || content.about;
  return <div className="editorial-page"><PageHero eyebrow={page.eyebrow} title={page.title} intro={page.intro} image={page.image} /><section className="editorial-story page-width"><div className="story-copy">{page.body.map((paragraph) => <p key={paragraph}>{t(paragraph)}</p>)}</div><div className="story-points">{page.points.map((point, index) => <div key={point}><span>0{index + 1}</span><strong>{t(point)}</strong></div>)}</div></section><section className="editorial-banner"><div className="page-width"><p className="eyebrow">{t('A considered approach')}</p><h2>{t('Good care gives you')}<br /><em>{t('more of your life back.')}</em></h2><Link className="button button-dark" to="/book">{t('Begin a conversation')} <ArrowRight size={17} /></Link></div></section></div>;
}

export function ServicesPage() {
  const { t } = useLanguage();
  const [filter, setFilter] = useState('All care');
  const filters = ['All care', 'Diagnostics', 'Prevention', 'Health Programs'];
  const filtered = services.filter((service) => filter === 'All care' || (filter === 'Diagnostics' && service.slug === 'precision-medicine') || (filter === 'Prevention' && service.slug === 'preventive-health') || (filter === 'Health Programs' && service.slug === 'health-programs'));
  return <div className="listing-page page-width"><PageHero eyebrow="Care, considered" title="A clearer way forward." intro="Explore the services and programs designed to help you understand more, live better and feel supported along the way." image={images.sanctuary} /><div className="filter-bar"><div>{filters.map((item) => <button className={filter === item ? 'selected' : ''} onClick={() => setFilter(item)} key={item}>{t(item)}</button>)}</div><span>{filtered.length} {t('pathways')}</span></div><div className="service-grid">{filtered.map((service, index) => <ServiceCard key={service.slug} service={service} index={index} />)}</div></div>;
}

function ServiceCard({ service, index }: { service: Service; index: number }) {
  const { t } = useLanguage();
  return <Link to={'/services/' + service.slug} className="service-card"><div className="service-card-image image-frame"><img src={service.image} alt="" /><span>0{index + 1}</span></div><div className="service-card-copy"><p className="eyebrow">{t(service.eyebrow)}</p><h2>{t(service.title)}</h2><p>{t(service.summary)}</p><span className="text-link">{t('Explore pathway')} <ArrowRight size={16} /></span></div></Link>;
}

export function ServiceDetailPage() {
  const { t } = useLanguage();
  const { slug } = useParams();
  const service = services.find((item) => item.slug === slug) || services[0];
  return <div className="detail-page"><PageHero eyebrow={service.eyebrow} title={service.title} intro={service.summary} image={service.image} /><section className="detail-intro page-width"><div><p className="eyebrow">{t('A personal path')}</p><h2>{t('Care that meets')}<br /><em>{t('you where you are.')}</em></h2></div><p>{t(service.description)}</p></section><section className="detail-process page-width"><p className="eyebrow">{t('The pathway')}</p><div className="process-grid">{service.details.map((detail, index) => <div key={detail}><span>0{index + 1}</span><h3>{t(detail)}</h3><p>{t('Thoughtfully coordinated with your goals, your context and the people you trust.')}</p></div>)}</div></section><section className="detail-cta"><div><p className="eyebrow eyebrow-light">{t('Ready when you are')}</p><h2>{t('Start with a')}<br /><em>{t('conversation.')}</em></h2><Link to="/book" className="button button-light">{t('Book a consultation')} <ArrowRight size={17} /></Link></div></section></div>;
}

export function DoctorsPage() {
  const { t } = useLanguage();
  const [doctors, setDoctors] = useState<Doctor[]>(api.mode === 'demo' ? demoDoctors : []);
  const [doctorsLoading, setDoctorsLoading] = useState(api.mode !== 'demo');
  const [searchParams] = useSearchParams();
  const [branches, setBranches] = useState<Array<{ id: string; name: string; city?: string }>>([]);
  const [nextTimes, setNextTimes] = useState<Record<string, string>>({});
  const [availabilityLoading, setAvailabilityLoading] = useState(true);
  const [availableToday, setAvailableToday] = useState(false);
  const [selectedLocation, setSelectedLocation] = useState(searchParams.get('location') ?? '');
  const [gender, setGender] = useState('');
  const [insurance, setInsurance] = useState('');
  const [minimumRating, setMinimumRating] = useState('');
  const [sort, setSort] = useState('earliest');
  const query = searchParams.get('q') ?? '';
  const specialty = searchParams.get('specialty') ?? '';
  useEffect(() => {
    api.listDoctors().then(setDoctors).finally(() => setDoctorsLoading(false));
    api.listBranches().then(setBranches);
  }, []);
  useEffect(() => {
    let active = true;
    setAvailabilityLoading(true);
    Promise.all(doctors.map(async (doctor) => {
      const slots = await api.listSlots(doctor.id, api.getToday());
      return [doctor.id, slots[0]?.start_at ?? ''] as const;
    })).then((entries) => {
      if (active) setNextTimes(Object.fromEntries(entries));
    }).finally(() => {
      if (active) setAvailabilityLoading(false);
    });
    return () => { active = false; };
  }, [doctors]);
  const hasRatings = doctors.some((doctor) => doctor.rating !== undefined);
  const hasGender = doctors.some((doctor) => doctor.gender !== undefined);
  const insuranceCompanies = [...new Set(doctors.flatMap((doctor) => doctor.insuranceCompanies ?? []))];
  const filtered = useMemo(() => {
    const result = doctors.filter((doctor) => {
      const branch = branches.find((item) => item.id === selectedLocation);
      const locationMatches = !selectedLocation || doctor.branchId === selectedLocation || doctor.branch === selectedLocation || (branch && (doctor.branch.includes(branch.name) || Boolean(branch.city && doctor.branch.includes(branch.city))));
      const ratingMatches = !minimumRating || (doctor.rating !== undefined && doctor.rating >= Number(minimumRating));
      const insuranceMatches = !insurance || doctor.insuranceCompanies?.includes(insurance);
      return (!specialty || doctor.specialty.toLocaleLowerCase().includes(specialty.toLocaleLowerCase()))
        && matchesDoctorSearch(doctor, query)
        && locationMatches
        && (!availableToday || Boolean(nextTimes[doctor.id]))
        && (!gender || doctor.gender === gender)
        && ratingMatches
        && insuranceMatches;
    });
    return result.sort((first, second) => {
      if (sort === 'price') return (first.consultationFee ?? Number.MAX_SAFE_INTEGER) - (second.consultationFee ?? Number.MAX_SAFE_INTEGER);
      if (sort === 'rating') return (second.rating ?? -1) - (first.rating ?? -1);
      const firstSlot = nextTimes[first.id] || '\uffff';
      const secondSlot = nextTimes[second.id] || '\uffff';
      return firstSlot.localeCompare(secondSlot);
    });
  }, [doctors, branches, selectedLocation, minimumRating, insurance, specialty, query, availableToday, gender, nextTimes, sort]);
  const formatPrice = (value: number | undefined): string => value === undefined || !Number.isFinite(value)
    ? t('Price unavailable')
    : new Intl.NumberFormat(undefined, { style: 'currency', currency: 'EGP', maximumFractionDigits: 0 }).format(value);
  const formatTime = (value?: string): string => value ? new Date(value).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }) : t('No available times listed');
  return <div className="listing-page page-width">
    <PageHero eyebrow="Find care near you" title="Find a doctor." intro="Search specialists and clinics, then compare the details that matter for your visit." image={chapterImages.doctors} />
    <div className="directory-tools">
      <form className="search-field" action="/doctors" role="search"><Search size={19} aria-hidden="true" /><input name="q" defaultValue={query} placeholder={t('Search by doctor, specialty, symptom, or clinic')} aria-label={t('Search specialists')} /><button type="submit" className="button button-dark">{t('Search')}</button></form>
      {api.mode === 'demo' && <span className="demo-note"><span className="status-dot"></span>{t('Demo content')}</span>}
    </div>
    <section className="doctor-discovery-filters" aria-label={t('Filter doctors')}>
      <label>{t('Location')}<select value={selectedLocation} onChange={(event) => setSelectedLocation(event.target.value)}>
        <option value="">{t('All locations')}</option>{branches.map((branch) => <option value={branch.id} key={branch.id}>{t(branch.name)}{branch.city ? ' · ' + t(branch.city) : ''}</option>)}
      </select></label>
      <label>{t('Sort by')}<select value={sort} onChange={(event) => setSort(event.target.value)}>
        <option value="earliest">{t('Earliest available')}</option><option value="price">{t('Lowest price')}</option><option value="rating" disabled={!hasRatings}>{t('Highest rated')}</option>
      </select></label>
      <label className="discovery-toggle"><input type="checkbox" checked={availableToday} onChange={(event) => setAvailableToday(event.target.checked)} disabled={availabilityLoading} />{t('Available today')}</label>
      <label>{t('Gender')}<select value={gender} onChange={(event) => setGender(event.target.value)} disabled={!hasGender}><option value="">{t('Any gender')}</option><option value="female">{t('Female')}</option><option value="male">{t('Male')}</option></select></label>
      <label>{t('Insurance')}<select value={insurance} onChange={(event) => setInsurance(event.target.value)} disabled={!insuranceCompanies.length}><option value="">{t('Any insurance')}</option>{insuranceCompanies.map((company) => <option value={company} key={company}>{company}</option>)}</select></label>
      <label>{t('Rating')}<select value={minimumRating} onChange={(event) => setMinimumRating(event.target.value)} disabled={!hasRatings}><option value="">{t('Any rating')}</option><option value="4">4+ {t('stars')}</option><option value="3">3+ {t('stars')}</option></select></label>
      {!hasRatings && <small className="filter-unavailable">{t('Ratings are not available yet.')}</small>}
      {!hasGender && <small className="filter-unavailable">{t('Gender information is not available yet.')}</small>}
      {!insuranceCompanies.length && <small className="filter-unavailable">{t('Insurance information is not available yet.')}</small>}
    </section>
    <div className="doctor-results-heading"><h2>{t(specialty || 'Doctors')}</h2><span>{filtered.length} {t('doctors')}</span></div>
    <div className="doctor-grid">
      {filtered.map((doctor) => <article key={doctor.id} className="doctor-card">
        <div className="doctor-card-profile">
          <div className="doctor-avatar">{doctor.photoUrl ? <img src={doctor.photoUrl} alt={t(doctor.name)} /> : doctor.initials}</div>
          <div><p className="eyebrow">{t(doctor.specialty)}</p><h2>{t(doctor.name)}</h2><span className="doctor-professional-title">{t(doctor.professionalTitle || 'Specialist')}</span></div>
        </div>
        <div className="doctor-card-details">
          <p className="doctor-rating"><Star size={16} aria-hidden="true" />{doctor.rating !== undefined ? `${doctor.rating.toFixed(1)} (${doctor.reviewCount ?? 0} ${t('reviews')})` : t('Not yet rated')}</p>
          <p><span className="doctor-detail-label">{t('Price')}</span><strong>{formatPrice(doctor.consultationFee)}</strong></p>
          <p><MapPin size={15} aria-hidden="true" /><span>{t(doctor.branch)}</span></p>
          <p><CalendarDays size={15} aria-hidden="true" /><span>{availabilityLoading ? t('Checking availability') : formatTime(nextTimes[doctor.id])}</span></p>
        </div>
        <div className="doctor-card-actions"><Link to={'/doctors/' + doctor.id} className="text-link">{t('View profile')} <ArrowRight size={15} /></Link><Link to="/book" className="button button-dark">{t('Book')}</Link></div>
      </article>)}
    </div>
    {!filtered.length && <p className="form-note" role="status">{doctorsLoading ? t('Loading doctors') : t('No doctors match these filters. Try changing your search or location.')}</p>}
  </div>;
}

export function DoctorDetailPage() {
  const { t, lang } = useLanguage();
  const { id } = useParams();
  const [doctor, setDoctor] = useState<Doctor | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedDate, setSelectedDate] = useState(api.getToday());
  const [slots, setSlots] = useState<Array<{ start_at: string; end_at: string; available: boolean }>>([]);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const dates = useMemo(() => Array.from({ length: 7 }, (_, index) => {
    const date = new Date(api.getToday() + 'T00:00:00.000Z');
    date.setUTCDate(date.getUTCDate() + index);
    return date.toISOString().slice(0, 10);
  }), []);
  useEffect(() => {
    let active = true;
    setLoading(true);
    if (!id) return () => { active = false; };
    api.getPublicDoctor(id).then((result) => {
      if (active) setDoctor(result);
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [id]);
  useEffect(() => {
    if (!id) return;
    let active = true;
    setLoadingSlots(true);
    api.listSlots(id, selectedDate, true).then((result) => {
      if (active) setSlots(result);
    }).finally(() => {
      if (active) setLoadingSlots(false);
    });
    return () => { active = false; };
  }, [id, selectedDate]);
  const formatProfilePrice = (value: number | undefined): string => value === undefined
    ? t('Price unavailable')
    : new Intl.NumberFormat(undefined, { style: 'currency', currency: 'EGP', maximumFractionDigits: 0 }).format(value);
  const formatProfileTime = (value: string): string => new Date(value).toLocaleTimeString(lang === 'ar' ? 'ar-EG' : 'en-EG', { hour: '2-digit', minute: '2-digit' });
  if (loading) return <div className="listing-page page-width"><p className="loading-state">{t('Loading doctor profile')}</p></div>;
  if (!doctor) return <div className="listing-page page-width"><p className="eyebrow">{t('Doctor profile')}</p><h1>{t('This profile is not available.')}</h1><Link to="/doctors" className="text-link">{t('Back to specialists')} <ArrowRight size={16} /></Link></div>;
  const whatsappText = encodeURIComponent(`${t('Appointment request')} - ${t(doctor.name)} - ${t(doctor.branch)}`);
  return <div className="doctor-profile page-width">
    <Link to="/doctors" className="back-link"><ArrowRight size={16} className="back-arrow" /> {t('Back to specialists')}</Link>
    <header className="doctor-profile-header">
      <div className="doctor-large-avatar">{doctor.photoUrl ? <img src={doctor.photoUrl} alt={t(doctor.name)} /> : doctor.initials}</div>
      <div className="doctor-profile-intro">
        <p className="eyebrow">{t(doctor.specialty)}</p>
        <h1>{t(doctor.name)}</h1>
        <p className="doctor-professional-title">{t(doctor.professionalTitle || 'Specialist')}</p>
        <p className="doctor-location"><MapPin size={16} /> {t(doctor.branch)}{doctor.clinicCity ? ', ' + t(doctor.clinicCity) : ''}</p>
        <div className="doctor-profile-price"><strong>{formatProfilePrice(doctor.consultationFee)}</strong><span>{t('Consultation price')}</span></div>
        <Link to={'/book?doctor=' + encodeURIComponent(doctor.id)} className="button button-dark">{t('Book this doctor')} <ArrowRight size={17} /></Link>
      </div>
    </header>
    <section className="doctor-profile-section">
      <h2>{t('About the doctor')}</h2>
      <p>{doctor.bio || t('Doctor biography has not been added yet.')}</p>
    </section>
    <div className="doctor-profile-columns">
      <section className="doctor-profile-section">
        <h2>{t('Education and experience')}</h2>
        {doctor.experienceYears !== undefined && <p><strong>{doctor.experienceYears} {t('years of experience')}</strong></p>}
        {doctor.education?.length ? <ul>{doctor.education.map((item) => <li key={item}>{t(item)}</li>)}</ul> : <p>{t('Education details have not been added yet.')}</p>}
        {doctor.languages.length > 0 && <p><strong>{t('Languages')}: </strong>{doctor.languages.map(t).join(' · ')}</p>}
      </section>
      <section className="doctor-profile-section">
        <h2>{t('Patient reviews')}</h2>
        {doctor.rating !== undefined ? <p className="doctor-review-summary"><Star size={18} /> <strong>{doctor.rating.toFixed(1)} / 5</strong> · {doctor.reviewCount ?? 0} {t('reviews')}</p> : <p>{t('No ratings yet.')}</p>}
        <p>{t('Written patient reviews are not available for this profile yet.')}</p>
      </section>
    </div>
    <section className="doctor-profile-section doctor-clinic-section">
      <h2>{t('Clinic')}</h2>
      <p className="doctor-location"><MapPin size={16} /> {t(doctor.branch)}{doctor.clinicCity ? ', ' + t(doctor.clinicCity) : ''}</p>
      {doctor.clinicAddress && <p>{t(doctor.clinicAddress)}</p>}
      {doctor.clinicPhone && <a href={'tel:' + doctor.clinicPhone}>{doctor.clinicPhone}</a>}
      {!doctor.clinicAddress && !doctor.clinicPhone && <p>{t('Clinic contact details are not available yet.')}</p>}
    </section>
    <section className="doctor-profile-section doctor-availability">
      <div className="doctor-availability-heading"><div><p className="eyebrow">{t('Choose a time')}</p><h2>{t('Available appointments')}</h2></div><span><Clock3 size={16} /> {t('Cairo time')}</span></div>
      <div className="profile-date-picker" role="group" aria-label={t('Choose date')}>
        {dates.map((option) => {
          const dateValue = new Date(option + 'T12:00:00Z');
          const weekday = dateValue.toLocaleDateString(lang === 'ar' ? 'ar-EG' : 'en-EG', { weekday: 'short' });
          return <button type="button" className={selectedDate === option ? 'profile-date selected' : 'profile-date'} key={option} aria-pressed={selectedDate === option} onClick={() => setSelectedDate(option)}>
            <span>{option === api.getToday() ? t('Today') : weekday}</span><strong>{dateValue.toLocaleDateString(lang === 'ar' ? 'ar-EG' : 'en-EG', { day: 'numeric' })}</strong>
          </button>;
        })}
      </div>
      <div className="profile-slot-grid" aria-live="polite">
        {loadingSlots ? <p className="loading-state">{t('Loading times')}</p> : slots.length ? slots.map((slot) => <button type="button" className={slot.available ? 'profile-slot' : 'profile-slot booked'} key={slot.start_at} disabled={!slot.available}>
          {formatProfileTime(slot.start_at)}{!slot.available && <span>{t('Booked')}</span>}
        </button>) : <p>{t('No available times for this date.')}</p>}
      </div>
      <Link to={'/book?doctor=' + encodeURIComponent(doctor.id)} className="button button-dark">{t('Continue to booking')} <ArrowRight size={17} /></Link>
    </section>
    <div className="doctor-profile-contact"><a className="button button-outline-light" href={'https://wa.me/?text=' + whatsappText} target="_blank" rel="noreferrer"><ShieldCheck size={17} /> {t('Ask about this doctor')}</a></div>
  </div>;
}

export function InsightsPage() {
  const { t } = useLanguage();
  return <div className="listing-page page-width"><PageHero eyebrow="The VITA journal" title="Ideas for a healthier tomorrow." intro="Notes on medicine, wellbeing, responsibility and the art of paying attention." image={images.human} /><div className="insight-grid">{insights.map((insight, index) => <Link key={insight.slug} to={'/insights/' + insight.slug} className={'insight-card insight-card-' + index}><div className="insight-image image-frame"><img src={insight.image} alt="" /></div><div><p className="eyebrow">{t(insight.category)}</p><h2>{t(insight.title)}</h2><p>{t(insight.excerpt)}</p><span className="text-link">{t(insight.readTime)} <ArrowRight size={16} /></span></div></Link>)}</div></div>;
}

export function InsightDetailPage() {
  const { t } = useLanguage();
  const { slug } = useParams();
  const insight = insights.find((item) => item.slug === slug) || insights[0];
  return <article className="article-page"><div className="article-header page-width"><p className="eyebrow">{t(insight.category)}</p><h1>{t(insight.title)}</h1><p>{t(insight.excerpt)}</p><span>{t(insight.readTime)}</span></div><div className="article-image image-frame"><img src={insight.image} alt="" /></div><div className="article-body"><p>{t('Health is full of signals. Some are loud, some are quiet and some only become clear when we give them enough time and attention.')}</p><p>{t('At VITA, we believe the role of modern care is not to overwhelm people with information.')} {t('It is to create a clearer path through it — one that combines evidence, experience and the context of a real life.')}</p><blockquote>“{t('The future of health should feel more understandable, more personal and more hopeful.')}”</blockquote><p>{t('That is why every conversation matters. Every question adds context. Every considered next step brings the science closer to the person it is here to serve.')}</p><Link to="/book" className="button button-dark">{t('Continue the conversation')} <ArrowRight size={17} /></Link></div></article>;
}

export function NotFoundPage() { const { t } = useLanguage(); return <div className="not-found page-width"><p className="eyebrow">{t('A quiet wrong turn')}</p><h1>{t('This page has')}<br /><em>{t('not arrived yet.')}</em></h1><p>{t('Let’s take you somewhere more useful.')}</p><Link to="/" className="button button-dark">{t('Return home')} <ArrowRight size={17} /></Link></div>; }
