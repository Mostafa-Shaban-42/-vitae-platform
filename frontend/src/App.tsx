import { ReactNode, useEffect, useState } from 'react';
import { Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { PublicShell, PortalShell } from '@/components/AppShell';
import AdminDashboard from '@/pages/AdminDashboard';
import DoctorManager from '@/components/admin/DoctorManager';
import { api, clearSession, getStoredToken } from '@/services/api/client';
import Home from '@/pages/Home';
import Booking from '@/pages/Booking';
import { DoctorDetailPage, DoctorsPage, EditorialPage, InsightDetailPage, InsightsPage, NotFoundPage, ServiceDetailPage, ServicesPage } from '@/pages/PublicPages';
import { PortalAudit, PortalDashboard, PortalLogin, PortalPatient } from '@/pages/Portal';
import { DoctorOnboarding, PatientAppointmentBooking, PatientDirectory, PatientRegistration } from '@/pages/PatientManagement';
import Waitlist from '@/pages/Waitlist';
import PatientJourney from '@/pages/PatientJourney';

function PublicLayout() { return <PublicShell><Outlet /></PublicShell>; }
function PortalLayout() {
  if (api.mode !== 'demo' && !getStoredToken()) return <Navigate to="/portal/login" replace />;
  return <PortalShell><Outlet /></PortalShell>;
}

function RoleGuard({ role, children }: { role: 'admin' | 'patient'; children?: ReactNode }) {
  const [access, setAccess] = useState<'checking' | 'allowed' | 'denied'>(() => role === 'admin' && api.mode === 'demo' ? 'allowed' : 'checking');
  const token = getStoredToken();
  useEffect(() => {
    if (role === 'admin' && api.mode === 'demo') {
      setAccess('allowed');
      return;
    }
    if (!token) {
      setAccess('denied');
      return;
    }
    let active = true;
    api.getCurrentIdentity().then((identity) => {
      if (!active) return;
      const roles = identity.roles.map((item) => item.toUpperCase());
      const authorized = role === 'admin'
        ? roles.includes('SUPER_ADMIN') || roles.includes('CLINIC_ADMIN')
        : roles.includes('PATIENT');
      setAccess(authorized ? 'allowed' : 'denied');
    }).catch((error: unknown) => {
      if (!active) return;
      if (typeof error === 'object' && error !== null && 'status' in error && error.status === 401) clearSession();
      setAccess('denied');
    });
    return () => { active = false; };
  }, [role, token]);

  if (access === 'checking') return <main className="role-gate-loading">VITA</main>;
  if (access === 'denied') return <Navigate to="/portal/login" replace />;
  return children ?? <Outlet />;
}

function LegacyAdminPortal({ children }: { children: ReactNode }) {
  return <PortalShell>{children}</PortalShell>;
}

export default function App() {
  return <Routes>
    <Route element={<PublicLayout />}>
      <Route path="/" element={<Home />} />
      <Route path="/about" element={<EditorialPage kind="about" />} />
      <Route path="/philosophy" element={<EditorialPage kind="philosophy" />} />
      <Route path="/science" element={<EditorialPage kind="science" />} />
      <Route path="/patient-experience" element={<EditorialPage kind="patient-experience" />} />
      <Route path="/facilities" element={<EditorialPage kind="facilities" />} />
      <Route path="/contact" element={<EditorialPage kind="contact" />} />
      <Route path="/privacy" element={<EditorialPage kind="privacy" />} />
      <Route path="/terms" element={<EditorialPage kind="terms" />} />
      <Route path="/services" element={<ServicesPage />} />
      <Route path="/services/:slug" element={<ServiceDetailPage />} />
      <Route path="/doctors" element={<DoctorsPage />} />
      <Route path="/doctors/:id" element={<DoctorDetailPage />} />
      <Route path="/insights" element={<InsightsPage />} />
      <Route path="/insights/:slug" element={<InsightDetailPage />} />
      <Route path="/book" element={<Booking />} />
      <Route path="/booking" element={<Booking />} />
      <Route path="/specialties" element={<ServicesPage />} />
      <Route path="/waitlist" element={<Waitlist />} />
      <Route path="*" element={<NotFoundPage />} />
    </Route>
    <Route path="/portal/login" element={<PortalLogin />} />
    <Route path="/login" element={<PortalLogin />} />
    <Route path="/patient/journey" element={<RoleGuard role="patient"><PatientJourney /></RoleGuard>} />
    <Route path="/admin/login" element={<PortalLogin />} />
    <Route path="/admin" element={<RoleGuard role="admin" />}>
      <Route index element={<AdminDashboard />} />
      <Route path="dashboard" element={<Navigate to="/admin" replace />} />
      <Route path="doctors" element={<AdminDashboard focus="doctors" />} />
      <Route path="patients" element={<LegacyAdminPortal><PatientDirectory /></LegacyAdminPortal>} />
      <Route path="branches" element={<LegacyAdminPortal><PortalDashboard /></LegacyAdminPortal>} />
      <Route path="specialties" element={<LegacyAdminPortal><ServicesPage /></LegacyAdminPortal>} />
      <Route path="appointments" element={<LegacyAdminPortal><PortalDashboard /></LegacyAdminPortal>} />
      <Route path="waitlist" element={<LegacyAdminPortal><PortalDashboard /></LegacyAdminPortal>} />
      <Route path="billing" element={<LegacyAdminPortal><PortalDashboard /></LegacyAdminPortal>} />
      <Route path="ai" element={<LegacyAdminPortal><PortalDashboard /></LegacyAdminPortal>} />
      <Route path="audit" element={<LegacyAdminPortal><PortalAudit /></LegacyAdminPortal>} />
    </Route>
    <Route path="/portal" element={<PortalLayout />}>
      <Route index element={<Navigate to="dashboard" replace />} />
      <Route path="dashboard" element={<PortalDashboard />} />
      <Route path="patients" element={<PatientDirectory />} />
      <Route path="patients/new" element={<PatientRegistration />} />
      <Route path="patients/:id/book" element={<PatientAppointmentBooking />} />
      <Route path="patients/:id" element={<PortalPatient />} />
      <Route path="doctors/new" element={<DoctorOnboarding />} />
      <Route path="audit" element={<PortalAudit />} />
    </Route>
  </Routes>;
}
