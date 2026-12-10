import { ReactNode, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { ArrowUpRight, ChevronDown, Globe2, Instagram, Linkedin, Menu, X } from 'lucide-react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { navItems } from '@/data/vitae';
import { useLanguage } from '@/context/LanguageContext';
import { api, getStoredToken } from '@/services/api/client';
import VitaAssistant from '@/components/VitaAssistant';

const ease = [0.22, 1, 0.36, 1] as const;

type PublicShellProps = { children: ReactNode };

export function PublicShell({ children }: PublicShellProps) {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const { t } = useLanguage();
  const isHome = location.pathname === '/';

  return (
    <div className="site-shell">
      <header className={'site-nav ' + (isHome ? 'site-nav-home' : '')}>
        <Link to="/" className="wordmark" aria-label={t('VITA home')}>VITA</Link>
        <nav className="desktop-nav" aria-label={t('Main navigation')}>
          {navItems.map((item) => <NavLink key={item.href} to={item.href} className={({ isActive }) => isActive ? 'active' : ''}>{t(item.label)}</NavLink>)}
        </nav>
        <div className="nav-actions">
          <LanguageSwitcher />
          <Link to="/book" className="button button-small button-dark">{t('Book a Consultation')} <ArrowUpRight size={15} /></Link>
          <button className="menu-button" aria-label={t('Open menu')} onClick={() => setOpen(true)}><Menu size={22} /></button>
        </div>
      </header>
      <AnimatePresence>
        {open && <motion.div className="mobile-drawer" initial={{ clipPath: 'inset(0 0 100% 0)' }} animate={{ clipPath: 'inset(0 0 0% 0)' }} exit={{ clipPath: 'inset(0 0 100% 0)' }} transition={{ duration: 0.65, ease }}>
          <div className="mobile-drawer-top"><Link to="/" className="wordmark" onClick={() => setOpen(false)}>VITA</Link><button className="menu-button" aria-label={t('Close menu')} onClick={() => setOpen(false)}><X size={22} /></button></div>
          <nav className="mobile-nav" aria-label={t('Mobile navigation')}>
            {navItems.map((item, index) => <motion.div key={item.href} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.06, duration: 0.5, ease }}><Link to={item.href} onClick={() => setOpen(false)}>{t(item.label)}<ArrowUpRight size={18} /></Link></motion.div>)}
            <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.38 }}><Link to="/portal/login" onClick={() => setOpen(false)}>{t('Clinical portal')} <ArrowUpRight size={18} /></Link></motion.div>
          </nav>
          <p className="drawer-caption">{t('Science for a more')}<br />{t('human tomorrow.')}</p>
        </motion.div>}
      </AnimatePresence>
      <main>{children}</main>
      <footer className="editorial-footer">
        <div className="footer-main">
          <div><Link to="/" className="wordmark wordmark-light">VITA</Link><p className="footer-lead">{t('لحياة أصح')}<br />{t('For a Healthier Life')}</p></div>
          <div className="footer-links"><div><p className="micro-label">{t('Explore')}</p><Link to="/science">{t('Science')}</Link><Link to="/services">{t('Care & treatments')}</Link><Link to="/about">{t('Our story')}</Link></div><div><p className="micro-label">{t('Connect')}</p><Link to="/book">{t('Book a consultation')}</Link><Link to="/contact">{t('Contact us')}</Link><Link to="/portal/login">{t('Clinical portal')}</Link></div></div>
          <div className="footer-note"><span className="footer-mark"><span></span><span></span><span></span></span><p>{t('Care, with a wider view.')}</p></div>
        </div>
        <div className="footer-bottom"><span>{t(api.mode === 'demo' ? '© 2026 VITA Health. Demo experience.' : '© 2026 VITA Health.')}</span><span><Link to="/privacy">{t('Privacy')}</Link><Link to="/terms">{t('Terms')}</Link></span><span className="socials"><Instagram size={16} /><Linkedin size={16} /></span></div>
      </footer>
      <VitaAssistant />
    </div>
  );
}

type PortalShellProps = { children: ReactNode };

export function PortalShell({ children }: PortalShellProps) {
  const [open, setOpen] = useState(false);
  const [isAdmin, setIsAdmin] = useState(api.mode === 'demo');
  const { t } = useLanguage();
  const links = [{ to: '/portal/dashboard', label: 'Today' }, { to: '/portal/patients', label: 'Patients' }, { to: '/portal/doctors/new', label: 'Clinic setup' }, { to: '/portal/audit', label: 'Audit trail' }];
  useEffect(() => {
    const token = getStoredToken();
    if (!token || api.mode === 'demo') return;
    let active = true;
    api.getCurrentIdentity().then((identity) => {
      if (active) setIsAdmin(identity.roles.some((role) => ['SUPER_ADMIN', 'CLINIC_ADMIN'].includes(role.toUpperCase())));
    }).catch(() => { if (active) setIsAdmin(false); });
    return () => { active = false; };
  }, []);
  return <div className="portal-shell">
    <aside className={'portal-sidebar ' + (open ? 'portal-sidebar-open' : '')}>
      <div className="portal-brand"><Link to="/" className="wordmark wordmark-light">VITA</Link><span className="portal-label">{t('Clinical portal')}</span><button className="portal-close" onClick={() => setOpen(false)} aria-label={t('Close portal menu')}><X size={20} /></button></div>
      <nav className="portal-nav" aria-label={t('Clinical portal')}>{links.map((link) => <NavLink key={link.to} to={link.to} onClick={() => setOpen(false)}>{t(link.label)}<ChevronDown size={15} /></NavLink>)}{isAdmin && <NavLink to="/admin" onClick={() => setOpen(false)}>{t('Admin dashboard')}<ChevronDown size={15} /></NavLink>}</nav>
      <div className="portal-sidebar-footer"><span className="status-dot"></span><span>{t(api.mode === 'demo' ? 'Demo session active' : 'Authenticated session')}</span><Link to="/" className="portal-public-link">{t('Return to public site')} <ArrowUpRight size={14} /></Link></div>
    </aside>
    <div className="portal-content"><header className="portal-topbar"><button className="portal-menu" onClick={() => setOpen(true)} aria-label={t('Open portal menu')}><Menu size={22} /></button><div><span className="micro-label">{t(api.mode === 'demo' ? 'Demo clinic' : 'Organization workspace')}</span><p>{t('Clinical workspace')}</p></div><LanguageSwitcher /><div className="portal-user"><span className="portal-user-name">{t('Authenticated session')}</span></div></header><main>{children}</main></div>
    <VitaAssistant />
  </div>;
}

export function LanguageSwitcher() {
  const { lang, setLanguage, t } = useLanguage();
  return <div className="language-switcher" aria-label={t('Language selector')}>
    <button type="button" className={lang === 'en' ? 'language-active' : ''} aria-pressed={lang === 'en'} onClick={() => setLanguage('en')}>EN</button>
    <span aria-hidden="true">|</span>
    <button type="button" className={lang === 'ar' ? 'language-active' : ''} aria-pressed={lang === 'ar'} onClick={() => setLanguage('ar')}>عربي</button>
    <Globe2 size={14} strokeWidth={1.5} aria-hidden="true" />
  </div>;
}

export function StatusPill({ status }: { status: string }) {
  const { t } = useLanguage();
  const label = t(status) || status.replace(/_/g, ' ').toLowerCase();
  return <span className={'status-pill status-' + status.toLowerCase()}>{label}</span>;
}
