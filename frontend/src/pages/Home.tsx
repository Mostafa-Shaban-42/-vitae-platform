import { FormEvent, useEffect, useMemo, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { ArrowRight, Baby, Bone, Brain, Ear, Eye, HeartPulse, MapPin, ScanFace, Search, Smile, Sparkles, Stethoscope, UserRound } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { demoDoctors, getSpecialtiesForSearch, images, matchesDoctorSearch, services, type Doctor } from '@/data/vitae';
import { useLanguage } from '@/context/LanguageContext';
import { api } from '@/services/api/client';

gsap.registerPlugin(ScrollTrigger);

export default function Home() {
  const reduceMotion = useReducedMotion();
  const { t } = useLanguage();
  const navigate = useNavigate();
  const [doctors, setDoctors] = useState<Doctor[]>(api.mode === 'demo' ? demoDoctors : []);
  const [branches, setBranches] = useState<Array<{ id: string; name: string; city?: string }>>([]);
  const [loadingSearchData, setLoadingSearchData] = useState(true);
  const [search, setSearch] = useState('');
  const specialties = [
    { name: 'Cardiology', arabic: 'قلب', icon: HeartPulse },
    { name: 'Orthopedics', arabic: 'عظام', icon: Bone },
    { name: 'Internal Medicine', arabic: 'باطنة', icon: Stethoscope },
    { name: 'Pediatrics', arabic: 'أطفال', icon: Baby },
    { name: 'Dermatology', arabic: 'جلدية', icon: ScanFace },
    { name: 'OB-GYN', arabic: 'نساء وتوليد', icon: UserRound },
    { name: 'Dentistry', arabic: 'أسنان', icon: Smile },
    { name: 'Ophthalmology', arabic: 'عيون', icon: Eye },
    { name: 'Neurology', arabic: 'مخ وأعصاب', icon: Brain },
    { name: 'ENT', arabic: 'أنف وأذن وحنجرة', icon: Ear },
  ];
  useEffect(() => {
    Promise.all([api.listDoctors(), api.listBranches()]).then(([doctorList, branchList]) => {
      setDoctors(doctorList);
      setBranches(branchList);
    }).finally(() => setLoadingSearchData(false));
  }, []);
  useEffect(() => {
    if (reduceMotion) return;
    const context = gsap.context(() => {
      gsap.from('.hero-reveal', { y: 60, opacity: 0, duration: 1.1, stagger: 0.08, ease: 'power4.out', delay: 0.2 });
      gsap.from('.hero-image', { scale: 1.08, duration: 1.8, ease: 'power3.out' });
      gsap.from('.specialty-card', { y: 24, opacity: 0, duration: 0.7, stagger: 0.05, ease: 'power3.out', delay: 0.2 });
      gsap.utils.toArray<HTMLElement>('.parallax-image').forEach((image) => gsap.to(image, { yPercent: -8, ease: 'none', scrollTrigger: { trigger: image, scrub: true } }));
    });
    return () => context.revert();
  }, [reduceMotion]);
  const visibleBranches = branches.length
    ? branches
    : api.mode === 'demo'
      ? [{ id: 'demo-branch', name: 'Cairo Sanctuary', city: 'Cairo' }]
      : [];
  const matchedDoctors = useMemo(() => doctors.filter((doctor) => matchesDoctorSearch(doctor, search)).slice(0, 4), [doctors, search]);
  const matchedBranches = useMemo(() => branches.filter((branch) => (branch.name + ' ' + (branch.city || '')).toLocaleLowerCase().includes(search.trim().toLocaleLowerCase())).slice(0, 3), [branches, search]);
  const matchedSpecialties = specialties.filter(({ name, arabic }) => name.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()) || arabic.includes(search.trim()) || getSpecialtiesForSearch(search).includes(name)).slice(0, 3);
  const submitSearch = (event: FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    if (search.trim()) navigate('/doctors?q=' + encodeURIComponent(search.trim()));
  };

  return <div className="home-page">
    <section className="hero-section">
      <div className="hero-image-wrap"><img className="hero-image" src={images.hero} alt="Botanical DNA structure in warm daylight" /></div>
      <div className="hero-shade"></div>
      <div className="hero-content page-width">
        <p className="eyebrow hero-reveal">{t('A healthier tomorrow')}</p>
        <h1 className="hero-title"><span className="hero-reveal">{t('Science for a More Human Tomorrow')}</span></h1>
        <p className="hero-copy hero-reveal">{t('Advanced medicine. A kinder world.')}<br />{t('For a Healthier Life — نحن نجمع الدقة العلمية برعاية إنسانية تعتني بك.')}</p>
        <div className="home-search-wrap hero-reveal">
          <form className="home-search" onSubmit={submitSearch} role="search">
            <Search size={20} aria-hidden="true" />
            <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder={t('Search by doctor, specialty, symptom, or clinic')} aria-label={t('Search by doctor, specialty, symptom, or clinic')} />
            <button type="submit" className="button button-dark">{t('Search')}</button>
          </form>
          {search.trim() && <div className="home-search-results" role="status" aria-live="polite">
            {matchedSpecialties.map((specialty) => <Link key={specialty.name} to={'/doctors?specialty=' + encodeURIComponent(specialty.name)}><span>{t(specialty.name)} / {specialty.arabic}</span><small>{t('Specialty')}</small></Link>)}
            {matchedDoctors.map((doctor) => <Link key={doctor.id} to={'/doctors?q=' + encodeURIComponent(doctor.name)}><span>{t(doctor.name)}</span><small>{t(doctor.specialty)} · {t(doctor.branch)}</small></Link>)}
            {matchedBranches.map((branch) => <Link key={branch.id} to={'/doctors?location=' + encodeURIComponent(branch.id)}><span>{t(branch.name)}</span><small>{t(branch.city || '')}</small></Link>)}
            {loadingSearchData && !matchedSpecialties.length && !matchedDoctors.length && !matchedBranches.length && <p>{t('Searching doctors and clinics')}</p>}
            {!loadingSearchData && !matchedSpecialties.length && !matchedDoctors.length && !matchedBranches.length && <p>{t('No matching doctors or clinics.')}</p>}
          </div>}
        </div>
        <div className="hero-actions hero-reveal"><Link to="/book" className="button button-dark">{t('Book a Consultation')} <ArrowRight size={17} /></Link><Link to="/science" className="text-link">{t('Explore our approach')} <ArrowRight size={17} /></Link></div>
      </div>
      <div className="hero-side-note"><span>{t('لحياة أصح')}</span><span>{t('Brighter days')}</span></div>
      <div className="hero-pagination"><span className="active"></span><span></span><span></span></div>
    </section>

    <section className="specialties-section section-pad">
      <div className="page-width">
        <div className="specialties-heading">
          <p className="eyebrow">التخصصات الطبية / Medical specialties</p>
          <h2>{t('Choose a specialty')}</h2>
        </div>
        <div className="specialties-grid">
          {specialties.map(({ name, arabic, icon: Icon }) => <Link
            to={'/doctors?specialty=' + encodeURIComponent(name)}
            className="specialty-card"
            key={name}
            aria-label={`${name} / ${arabic}`}
          >
            <Icon size={27} strokeWidth={1.7} aria-hidden="true" />
            <span className="specialty-name-en">{name}</span>
            <span className="specialty-name-ar" lang="ar" dir="rtl">{arabic}</span>
          </Link>)}
        </div>
      </div>
    </section>

    <section className="philosophy-section section-pad">
      <div className="page-width philosophy-grid"><div className="philosophy-copy dark-panel"><p className="eyebrow eyebrow-light">{t('Our philosophy')}</p><h2>{t('Health Is')}<br />{t('a More')} <em>{t('Beautiful')}</em><br />{t('Future')}</h2><p>{t('We believe medicine should do more than treat — it should empower. Our approach blends cutting-edge science with genuine human care, because a healthier world begins with healthier people.')}</p><Link to="/about" className="button button-outline-light">{t('Our story')} <ArrowRight size={17} /></Link></div><div className="philosophy-image image-frame"><img className="parallax-image" src={images.arch} alt={t('Sunlit arch opening onto the Mediterranean')} /><div className="image-stamp"><span>{t('People')}</span><span>{t('Science')}</span><span>{t('A brighter')}</span><span>{t('tomorrow')}</span></div></div><div className="philosophy-copy light-panel"><p className="eyebrow">{t('A kinder tomorrow')}</p><h2>{t('Where')}<br />{t('Science Meets')}<br />{t('a Brighter You')}</h2><p>{t('From preventive care to advanced treatments, we’re here to help you live with greater vitality, clarity, and purpose.')}</p><Link to="/book" className="text-link">{t('Begin a conversation')} <ArrowRight size={16} /></Link></div></div>
    </section>

    <section className="science-section section-pad page-width"><div className="section-intro split-intro"><div><p className="eyebrow">{t('Science, with a soul')}</p><h2>{t('Precision is')}<br /><em>{t('personal.')}</em></h2></div><div><p>{t('We translate the complexity of modern medicine into a clear, considered path forward. Every result is a starting point for a better conversation.')}</p><Link to="/science" className="text-link">{t('Discover our science')} <ArrowRight size={17} /></Link></div></div><div className="science-cards"><div className="science-feature image-frame"><img className="parallax-image" src={images.sanctuary} alt={t('Light-filled wellness interior')} /><div className="science-feature-caption"><span className="eyebrow eyebrow-light">{t('Human in the loop')}</span><h3>{t('Intelligence that listens before it advises.')}</h3><Link to="/science" className="circle-arrow circle-arrow-light"><ArrowRight size={16} /></Link></div></div><div className="science-list"><article><span>01</span><div><h3>{t('See the whole picture')}</h3><p>{t('We connect the details that other approaches leave apart.')}</p></div></article><article><span>02</span><div><h3>{t('Make complexity clear')}</h3><p>{t('Insight is only useful when it helps you make a decision.')}</p></div></article><article><span>03</span><div><h3>{t('Keep care human')}</h3><p>{t('Technology should create more room for attention, not less.')}</p></div></article></div></div></section>

    <section className="experience-section"><div className="experience-image image-frame"><img className="parallax-image" src={images.human} alt={t('Person holding a flower in a thoughtful moment')} /></div><div className="experience-copy"><p className="eyebrow">{t('The VITA experience')}</p><h2>{t('Care that')}<br /><em>{t('stays with you.')}</em></h2><p>{t('From your first question to the details that follow, our teams make space for context, comfort and the person behind every appointment.')}</p><div className="experience-actions"><Link to="/patient-experience" className="button button-dark">{t('Your journey')} <ArrowRight size={17} /></Link><Link to="/portal/login" className="text-link">{t('Patient portal')} <ArrowRight size={16} /></Link></div></div></section>

    <section className="specialists-section section-pad page-width"><div className="section-intro split-intro"><div><p className="eyebrow">{t('A considered circle')}</p><h2>{t('Meet the people')}<br />{t('behind the')} <em>{t('care.')}</em></h2></div><div><p>{t('Our specialists bring deep expertise and an open, collaborative way of working. The right conversation can change the shape of a life.')}</p><Link to="/doctors" className="text-link">{t('Meet our specialists')} <ArrowRight size={17} /></Link></div></div><div className="specialist-preview">{doctors.length ? doctors.slice(0, 3).map((doctor, index) => <article className="featured-doctor" key={doctor.id}><span className={'featured-doctor-image portrait-' + ['one', 'two', 'three'][index % 3]} aria-hidden="true"></span><div className="featured-doctor-copy"><p className="eyebrow">{t(doctor.specialty)}</p><h3>{t(doctor.name)}</h3><span>{t(doctor.branch)}</span><Link to={'/book?doctor=' + encodeURIComponent(doctor.id)} className="text-link">{t('Book with')} {t(doctor.name)} <ArrowRight size={15} /></Link></div></article>) : <p className="form-note">{t('The live specialist directory is currently unavailable.')}</p>}<div className="specialist-quote"><Sparkles size={22} strokeWidth={1.3} /><p>“{t('The most advanced care begins with the simplest act: paying attention.')}”</p><span className="eyebrow">{t('VITA clinical team')}</span></div></div></section>

    <section className="branches-section section-pad"><div className="page-width"><div className="section-intro split-intro"><div><p className="eyebrow">{t('Our sanctuaries')}</p><h2>{t('Room for')}<br /><em>{t('better care.')}</em></h2></div><div><p>{t('Our clinics are designed around light, privacy and the unhurried rhythm of good care.')}</p><Link to="/facilities" className="text-link">{t('Explore our spaces')} <ArrowRight size={17} /></Link></div></div><div className="branch-grid">{visibleBranches.slice(0, 3).map((branch, index) => <article className="branch-card" key={branch.id}><div className={'branch-image branch-image-' + index}><img src={[images.sanctuary, images.arch, images.human][index]} alt="" /></div><div className="branch-copy"><p className="eyebrow">{t('VITA sanctuary')}</p><h3>{t(branch.name)}</h3><p><MapPin size={14} /> {t(branch.city || '')}</p></div></article>)}</div>{!visibleBranches.length && <p className="form-note">{t('The live clinic directory is currently unavailable.')}</p>}</div></section>

    <section className="sanctuary-cta"><img src={images.hero} alt={t('Flowers and light')} /><div className="sanctuary-overlay"></div><div className="sanctuary-content"><p className="eyebrow eyebrow-light">{t('Begin with a conversation')}</p><h2>{t('A more human')}<br /><em>{t('tomorrow')}</em> {t('starts here.')}</h2><Link to="/book" className="button button-light">{t('Book a consultation')} <ArrowRight size={17} /></Link></div></section>

    <section className="home-service-ribbon page-width"><span className="eyebrow">{t('The VITA perspective')}</span>{services.slice(0, 3).map((service) => <Link key={service.slug} to={'/services/' + service.slug}><span>{t(service.title)}</span><ArrowRight size={15} /></Link>)}</section>
  </div>;
}
