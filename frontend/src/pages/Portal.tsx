import { FormEvent, useEffect, useState } from "react";
import {
  ArrowRight,
  Check,
  FileCheck2,
  Fingerprint,
  LoaderCircle,
  LockKeyhole,
  Plus,
  RefreshCw,
  Sparkles,
  UserRound,
  X,
} from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  api,
  clearSession,
  storeSession,
  type PatientSummary,
} from "@/services/api/client";
import { LanguageSwitcher, StatusPill } from "@/components/AppShell";
import { useLanguage } from "@/context/LanguageContext";

export function PortalLogin() {
  const navigate = useNavigate();
  const { t } = useLanguage();
  const [email, setEmail] = useState(import.meta.env.DEV ? "admin@vita.health" : "");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState("");
  const signIn = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setSubmitting(true);
    setMessage("");
    try {
      const result = await api.login(email, password);
      storeSession(result.access_token, result.organization_id);
      try {
        const identity = await api.getCurrentIdentity();
        const roles = identity.roles.map((role) => role.toUpperCase());
        navigate(roles.includes("PATIENT") ? "/patient/journey" : roles.includes("SUPER_ADMIN") || roles.includes("CLINIC_ADMIN") ? "/admin" : "/portal/dashboard");
      } catch {
        navigate("/portal/dashboard");
      }
    } catch (error) {
      setMessage(t(error instanceof Error ? error.message : "Sign-in failed. Please try again."));
    } finally {
      setSubmitting(false);
    }
  };
  const demoEntry = async (): Promise<void> => {
    setSubmitting(true);
    try {
      const result = await api.login("demo@vita.health", "demo");
      storeSession(result.access_token, result.organization_id);
      navigate("/admin");
    } finally {
      setSubmitting(false);
    }
  };
  return (
    <div className="portal-login">
      <div className="portal-login-art">
        <div className="portal-login-art-shade"></div>
        <Link to="/" className="wordmark wordmark-light">
          VITA
        </Link>
        <div className="portal-login-art-copy">
          <p className="eyebrow eyebrow-light">{t("Clinical portal")}</p>
          <h1>
            {t("Care is a")}<br />
            <em>{t("shared language.")}</em>
          </h1>
          <p>{t("For the people who turn science into a more human tomorrow.")}</p>
        </div>
        <span className="portal-login-caption">
          {t("Secure clinical workspace · 2026")}
        </span>
      </div>
      <div className="portal-login-form">
        <div className="login-form-inner">
          <div className="login-top">
            <Link to="/" className="wordmark">
              VITA
            </Link>
            <LanguageSwitcher />
          </div>
          <p className="eyebrow">{t("Welcome back")}</p>
          <h2>
            {t("Sign in to")}
            <br />
            <em>{t("your workspace.")}</em>
          </h2>
          <form onSubmit={signIn}>
            <label>
              {t("Work email")}
              <input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </label>
            <label>
              {t("Password")}
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
              />
            </label>
            {message && <p className="form-error">{message}</p>}
            <button
              className="button button-dark login-submit"
              disabled={submitting}
            >
              {submitting ? (
                <>
                  <LoaderCircle className="spin" size={17} /> {t("Opening workspace")}
                </>
              ) : (
                <>
                  {t("Sign in")} <ArrowRight size={17} />
                </>
              )}
            </button>
          </form>
          {api.mode === "demo" && <>
            <div className="login-divider">
              <span>{t("or")}</span>
            </div>
            <button
              className="demo-entry"
              onClick={demoEntry}
              disabled={submitting}
            >
              <Sparkles size={17} /> {t("Enter Demo Mode")}
            </button>
          </>}
          <p className="login-note">
            <LockKeyhole size={14} /> {t("Your clinical workspace is protected by secure access controls.")}
          </p>
        </div>
      </div>
    </div>
  );
}

type Appointment = {
  id: string;
  patient: string;
  time: string;
  service: string;
  status: string;
};

export function PortalDashboard() {
  const { t, lang } = useLanguage();
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [waitlist, setWaitlist] = useState<
    Array<{ id: string; patient: string; request: string; priority: string }>
  >([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError("");
    Promise.all([api.listAppointments(), api.listWaitlist()]).then(
      ([nextAppointments, nextWaitlist]) => {
        if (active) {
          setAppointments(nextAppointments);
          setWaitlist(nextWaitlist);
          setLoading(false);
        }
      },
    ).catch(() => {
      if (active) {
        setLoadError(t("Clinic data could not be loaded."));
        setLoading(false);
      }
    });
    return () => { active = false; };
  }, [refreshKey, t]);
  const transition = async (appointment: Appointment): Promise<void> => {
    const nextStatus =
      appointment.status === "CONFIRMED"
        ? "CHECKED_IN"
        : appointment.status === "CHECKED_IN"
          ? "IN_CONSULTATION"
          : "COMPLETED";
    const success = await api.transitionAppointment(appointment.id, nextStatus);
    if (success) {
      setAppointments((current) =>
        current.map((item) =>
          item.id === appointment.id ? { ...item, status: nextStatus } : item,
        ),
      );
      setNotice(t("Appointment status updated."));
      window.setTimeout(() => setNotice(""), 2400);
    }
  };
  return (
    <div className="portal-page">
      <div className="portal-page-heading">
        <div>
          <p className="eyebrow">{new Date().toLocaleDateString(lang === "ar" ? "ar-EG" : "en", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</p>
          <h1>
            {t("Good morning,")}
            <br />
            <em>{t("care team.")}</em>
          </h1>
        </div>
        <div className="live-badge">
          <span className="pulse-dot"></span> {t(api.mode === "demo" ? "Demo data" : loadError ? "Service unavailable" : loading ? "Loading clinic data" : "Clinic data loaded")}
        </div>
      </div>
      {loadError && <p className="form-error" role="alert">{loadError}</p>}
      {notice && (
        <div className="portal-notice">
          <Check size={16} /> {notice}
        </div>
      )}
      <div className="portal-metrics">
        <div>
          <span>{t("Today’s visits")}</span>
          <strong>
            {loading || loadError ? "—" : appointments.length.toString().padStart(2, "0")}
          </strong>
          <small>{t("Across all pathways")}</small>
        </div>
        <div>
          <span>{t("Awaiting attention")}</span>
          <strong>
            {loading || loadError
              ? "—"
              : appointments
                  .filter((item) => item.status !== "COMPLETED")
                  .length.toString()
                  .padStart(2, "0")}
          </strong>
          <small>{t("Care moments in motion")}</small>
        </div>
        <div>
          <span>{t("Priority waitlist")}</span>
          <strong>
            {loading || loadError ? "—" : waitlist.length.toString().padStart(2, "0")}
          </strong>
          <small>{t("People to keep close")}</small>
        </div>
      </div>
      <div className="portal-grid">
        <section className="portal-card schedule-card">
          <div className="portal-card-heading">
            <div>
              <p className="eyebrow">{t("The day ahead")}</p>
              <h2>{t("Clinic schedule")}</h2>
            </div>
            <button className="icon-button" aria-label={t("Refresh schedule")} onClick={() => setRefreshKey((current) => current + 1)}>
              <RefreshCw size={17} />
            </button>
          </div>
          <div className="schedule-list">
            {loading ? (
              <div className="loading-state">
                <LoaderCircle className="spin" size={20} /> {t("Loading today’s care")}
              </div>
            ) : loadError ? (
              <p className="form-note">{loadError}</p>
            ) : appointments.length ? (
              appointments.map((appointment) => (
                <div className="schedule-row" key={appointment.id}>
                  <time>{appointment.time}</time>
                  <div>
                    <strong>{t(appointment.patient)}</strong>
                    <span>{t(appointment.service)}</span>
                  </div>
                  <StatusPill status={appointment.status} />
                  <button
                    className="row-action"
                    onClick={() => transition(appointment)}
                    aria-label={t("Advance appointment")}
                  >
                    <ArrowRight size={16} />
                  </button>
                </div>
              ))
            ) : (
              <p className="form-note">{t("No appointments were returned for this clinic.")}</p>
            )}
          </div>
        </section>
        <section className="portal-card waitlist-card">
          <div className="portal-card-heading">
            <div>
              <p className="eyebrow">{t("Automated queue")}</p>
              <h2>{t("Priority waitlist")}</h2>
            </div>
            <span className="small-count">{waitlist.length}</span>
          </div>
          <div className="waitlist-list">
            {waitlist.map((item) => (
              <div className="waitlist-row" key={item.id}>
                <div className="wait-avatar">
                  <UserRound size={16} />
                </div>
                <div>
                  <strong>{t(item.patient)}</strong>
                  <span>{t(item.request)}</span>
                </div>
                <span
                  className={"priority priority-" + item.priority.toLowerCase()}
                >
                  {t(item.priority)}
                </span>
              </div>
            ))}
          </div>
          <button className="outline-action">
            <Plus size={16} /> {t("Add to waitlist")}
          </button>
        </section>
      </div>
      <div className="portal-feed">
        <span className="pulse-dot"></span>
        <strong>{t("Live clinic feed")}</strong>
        <span>{t("New activity will appear here as the day unfolds.")}</span>
        <Link to="/portal/audit">
          {t("View audit trail")} <ArrowRight size={15} />
        </Link>
        <Link to="/patient/journey">
          {t("My Health Journey")} <ArrowRight size={15} />
        </Link>
      </div>
    </div>
  );
}

export function PortalPatient() {
  const { t } = useLanguage();
  const { id } = useParams();
  const [patient, setPatient] = useState<PatientSummary | null>(null);
  const [loadError, setLoadError] = useState("");
  const [consent, setConsent] = useState(false);
  const [signed, setSigned] = useState(false);
  const [insight, setInsight] = useState(false);
  useEffect(() => {
    let active = true;
    setPatient(null);
    setLoadError("");
    api.getPatientSummary(id || "").then((result) => {
      if (active) setPatient(result);
    }).catch((error: unknown) => {
      if (active) setLoadError(t(error instanceof Error ? error.message : "The patient record could not be loaded."));
    });
    return () => { active = false; };
  }, [id, t]);
  if (loadError)
    return <div className="portal-page patient-page"><p className="form-error" role="alert">{loadError}</p><Link to="/portal/dashboard" className="back-link">{t("Back to today")}</Link></div>;
  if (!patient)
    return (
      <div className="loading-state page-width">
        <LoaderCircle className="spin" size={20} /> {t("Opening patient record")}
      </div>
    );
  return (
    <div className="portal-page patient-page">
      <Link to="/portal/dashboard" className="back-link">
        <ArrowRight size={16} className="back-arrow" /> {t("Back to today")}
      </Link>
      <div className="patient-heading">
        <div className="patient-avatar">AN</div>
        <div>
          <p className="eyebrow">{t(api.mode === "demo" ? "Patient record · Demo" : "Patient record")}</p>
          <h1>{patient.name || t("Clinical summary")}</h1>
          <span>
            {patient.patient_id ? t("Patient ID") + ": " + patient.patient_id : t(patient.status || "Clinical summary")}
            {patient.lastVisit ? " · " + t("Last visit") + " " + patient.lastVisit : ""}
          </span>
        </div>
      </div>
      <div className="patient-grid">
        <section className="portal-card patient-summary">
          <div className="portal-card-heading">
            <div>
              <p className="eyebrow">{t("At a glance")}</p>
              <h2>{t(api.mode === "demo" ? "Care summary" : "Clinical summary")}</h2>
            </div>
            <span className="status-pill status-confirmed">
              {t(patient.status || "Loaded")}
            </span>
          </div>
          {api.mode === "demo" ? <div className="summary-fields">
            <div>
              <span>{t("Current focus")}</span>
              <strong>{t(patient.careFocus || "Not specified")}</strong>
            </div>
            <div>
              <span>{t("Preferred language")}</span>
              <strong>{t("English · العربية")}</strong>
            </div>
            <div>
              <span>{t("Primary sanctuary")}</span>
              <strong>{t("Cairo Sanctuary")}</strong>
            </div>
          </div> : <div className="summary-fields">
            {[
              [t("Allergies"), (patient.allergies || []).map((item) => item.substance + (item.severity ? " · " + item.severity : "")).join(", ")],
              [t("Conditions"), (patient.conditions || []).map((item) => item.name + (item.status ? " · " + item.status : "")).join(", ")],
              [t("Medications"), (patient.medications || []).map((item) => item.name + (item.dose ? " · " + item.dose : "")).join(", ")],
            ].map(([label, value]) => <div key={label}><span>{label}</span><strong>{value || t("None recorded")}</strong></div>)}
          </div>}
        </section>
        {api.mode === "demo" ? <section className="portal-card patient-actions">
          <p className="eyebrow">{t("Clinical actions")}</p>
          <h2>{t("Keep care moving.")}</h2>
          <button
            className={consent ? "action-row complete" : "action-row"}
            onClick={() => setConsent(true)}
          >
            <span>
              <ShieldIcon />
            </span>
            <div>
              <strong>
                {t(consent ? "Consent recorded" : "Record digital consent")}
              </strong>
              <small>
                {consent
                  ? t("AI processing consent · Policy 2026.1")
                  : t("Treatment and AI processing")}
              </small>
            </div>
            {consent ? <Check size={18} /> : <ArrowRight size={17} />}
          </button>
          <button
            className={signed ? "action-row complete" : "action-row"}
            onClick={() => setSigned(true)}
          >
            <span>
              <FileCheck2 size={18} />
            </span>
            <div>
              <strong>
                {t(signed ? "Visit note signed" : "Sign visit note")}
              </strong>
              <small>
                {signed
                  ? t("Signed just now · Demo session")
                  : t("Complete the clinical note")}
              </small>
            </div>
            {signed ? <Check size={18} /> : <ArrowRight size={17} />}
          </button>
          <button
            className={insight ? "action-row complete" : "action-row"}
            onClick={() => setInsight(true)}
          >
            <span>
              <Sparkles size={18} />
            </span>
            <div>
              <strong>
                {insight
                  ? t("Insight ready for review")
                  : t("Generate responsible AI insight")}
              </strong>
              <small>
                {insight
                  ? t("Human review required before use")
                  : t("Clinical summary · Human in the loop")}
              </small>
            </div>
            {insight ? <Check size={18} /> : <ArrowRight size={17} />}
          </button>
        </section> : <section className="portal-card patient-actions"><p className="eyebrow">{t("Clinical actions")}</p><h2>{t("No action was recorded")}</h2><p>{t("Clinical actions are not connected in this interface. Nothing was changed in the patient record.")}</p></section>}
      </div>
      {api.mode === "demo" && <section className="portal-card note-card">
        <div>
          <p className="eyebrow">{t("Latest clinical note")}</p>
          <h2>{t("A clear next step.")}</h2>
          <p>
            {t("The patient is ready for a preventive health review. Confirm current goals, review the latest diagnostic picture and agree on a realistic next step.")}
          </p>
        </div>
        <div className="note-status">
          <Fingerprint size={23} />
          <span>{t("Private and auditable")}</span>
        </div>
      </section>}
    </div>
  );
}

function ShieldIcon() {
  return <LockKeyhole size={18} />;
}

export function PortalAudit() {
  const { t } = useLanguage();
  const [logs, setLogs] = useState<
    Array<{ action: string; actor: string; time: string }>
  >([]);
  const [verified, setVerified] = useState<{
    verified: boolean;
    message: string;
  } | null>(null);
  const [loadError, setLoadError] = useState("");
  useEffect(() => {
    let active = true;
    api.listAuditLogs().then(setLogs).catch((error: unknown) => {
      if (active) setLoadError(t(error instanceof Error ? error.message : "Audit records are unavailable."));
    });
    return () => { active = false; };
  }, [t]);
  const verify = async (): Promise<void> =>
    setVerified(await api.verifyAudit());
  return (
    <div className="portal-page audit-page">
      <div className="portal-page-heading">
        <div>
          <p className="eyebrow">{t("Trust, made visible")}</p>
          <h1>
            {t("Audit")}
            <br />
            <em>{t("trail.")}</em>
          </h1>
        </div>
        <button className="button button-dark" onClick={verify}>
          <Fingerprint size={17} /> {t("Verify chain")}
        </button>
      </div>
      {verified && (
        <div className="verification-banner">
            <span className="success-mark small">
            {verified.verified ? <Check size={18} /> : <X size={18} />}
          </span>
          <div>
            <strong>
              {t(verified.verified ? "Chain verified" : "Review required")}
            </strong>
              <span>{t(verified.message)}</span>
          </div>
          <button
            onClick={() => setVerified(null)}
            aria-label={t("Dismiss verification")}
          >
            <X size={17} />
          </button>
        </div>
      )}
      <section className="portal-card audit-card">
        <div className="portal-card-heading">
          <div>
            <p className="eyebrow">{t("Immutable activity")}</p>
            <h2>{t("Recent events")}</h2>
          </div>
          <span className="status-pill status-confirmed">{t("Tamper-evident")}</span>
        </div>
        {loadError && <p className="form-error" role="alert">{loadError}</p>}
        <div className="audit-list">
          {logs.map((log) => (
            <div className="audit-row" key={log.action}>
              <span className="audit-icon">
                <Check size={15} />
              </span>
              <div>
                <strong>{t(log.action)}</strong>
                <span>{t(log.actor)}</span>
              </div>
              <time>{t(log.time)}</time>
            </div>
          ))}
          {!loadError && logs.length === 0 && <p className="form-note">{t("No audit events were returned.")}</p>}
        </div>
      </section>
      <button
        className="logout-link"
        onClick={() => {
          clearSession();
          window.location.href = "/portal/login";
        }}
      >
        {t(api.mode === "demo" ? "Sign out of demo session" : "Sign out")}
      </button>
    </div>
  );
}
