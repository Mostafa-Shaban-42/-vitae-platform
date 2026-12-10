import { Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { PublicShell, PortalShell } from '@/components/AppShell';
import { api, getStoredToken } from '@/services/api/client';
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
    <Route path="/patient/journey" element={<PatientJourney />} />
    <Route path="/admin/login" element={<PortalLogin />} />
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
    <Route path="/admin" element={<PortalLayout />}>
      <Route index element={<Navigate to="dashboard" replace />} />
      <Route path="dashboard" element={<PortalDashboard />} />
      <Route path="patients" element={<PatientDirectory />} />
      <Route path="branches" element={<PortalDashboard />} />
      <Route path="specialties" element={<ServicesPage />} />
      <Route path="doctors" element={<DoctorOnboarding />} />
      <Route path="appointments" element={<PortalDashboard />} />
      <Route path="waitlist" element={<PortalDashboard />} />
      <Route path="billing" element={<PortalDashboard />} />
      <Route path="ai" element={<PortalDashboard />} />
      <Route path="audit" element={<PortalAudit />} />
    </Route>
  </Routes>;
}
