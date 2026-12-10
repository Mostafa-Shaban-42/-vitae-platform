import { useState } from 'react';
import { CalendarDays, ChevronDown, ClipboardList, Stethoscope } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import type { JourneyVisit } from './types';

type JourneyTimelineProps = {
  visits: JourneyVisit[];
  isMock: boolean;
};

const statusLabels: Record<JourneyVisit['status'], string> = {
  completed: 'Completed',
  upcoming: 'Upcoming',
  cancelled: 'Cancelled',
  missed: 'Missed',
};

export default function JourneyTimeline({ visits, isMock }: JourneyTimelineProps) {
  const { t, lang } = useLanguage();
  const [expandedId, setExpandedId] = useState<string | null>(visits[0]?.id ?? null);
  const dateLocale = lang === 'ar' ? 'ar-EG' : 'en';

  return (
    <section className="journey-panel timeline-panel" aria-labelledby="journey-timeline-title">
      <div className="journey-section-heading">
        <div>
          <p className="eyebrow">{t('A record of your care')}</p>
          <h2 id="journey-timeline-title">{t('Visit timeline')}</h2>
        </div>
        {isMock && <span className="journey-demo-label">{t('Sample data')}</span>}
      </div>
      <div className="journey-timeline-scroll">
        {visits.length ? <ol className="journey-timeline-list">
          {visits.map((visit) => {
            const expanded = expandedId === visit.id;
            return (
              <li className={'journey-timeline-item timeline-' + visit.status} key={visit.id}>
                <span className="journey-timeline-marker" aria-hidden="true" />
                <button
                  className="journey-visit-toggle"
                  aria-expanded={expanded}
                  onClick={() => setExpandedId(expanded ? null : visit.id)}
                >
                  <span className="journey-visit-date"><CalendarDays size={15} />
                    {new Date(visit.date).toLocaleDateString(dateLocale, { day: 'numeric', month: 'long', year: 'numeric' })}
                  </span>
                  <span className="journey-visit-main">
                    <strong>{visit.diagnosis}</strong>
                    <span><Stethoscope size={14} /> {visit.doctor} · {visit.specialty}</span>
                  </span>
                  <span className="journey-status">{t(statusLabels[visit.status])}</span>
                  <ChevronDown className={expanded ? 'journey-chevron expanded' : 'journey-chevron'} size={18} />
                </button>
                {expanded && <div className="journey-visit-details">
                  <p><ClipboardList size={15} /> <strong>{t('Diagnosis')}</strong> {visit.diagnosis}</p>
                  <div className="journey-medication-list">
                    <strong>{t('Prescribed medication')}</strong>
                    {visit.medications.length ? visit.medications.map((medication) => <span key={medication}>{medication}</span>) : <span>{t('No medication recorded')}</span>}
                  </div>
                  <button className="journey-details-button" onClick={() => setExpandedId(expanded ? null : visit.id)}>{t('Hide details')}</button>
                </div>}
              </li>
            );
          })}
        </ol> : <p className="journey-empty-note">{t('No visits are available yet.')}</p>}
      </div>
    </section>
  );
}