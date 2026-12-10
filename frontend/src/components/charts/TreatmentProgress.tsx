import { useEffect, useState } from 'react';
import { Check, Pill } from 'lucide-react';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { useLanguage } from '@/context/LanguageContext';
import type { PatientMedication } from './types';

type TreatmentProgressProps = { patientId: string; medications: PatientMedication[]; isMock: boolean; onCompletionChange: (completion: number) => void };
const treatmentStages = [
  { label: 'Diagnosis', value: 100 },
  { label: 'Treatment', value: 70 },
  { label: 'Tests', value: 60 },
  { label: 'Follow-up', value: 40 },
];

function readCheckedMedicationIds(storageKey: string): string[] {
  try {
    const saved = window.localStorage.getItem(storageKey);
    const parsed: unknown = saved ? JSON.parse(saved) : [];
    return Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === 'string') : [];
  } catch {
    return [];
  }
}

export default function TreatmentProgress({ patientId, medications, isMock, onCompletionChange }: TreatmentProgressProps) {
  const { t } = useLanguage();
  const storageKey = `vitae-treatment-${patientId}`;
  const [checkedState, setCheckedState] = useState(() => ({ storageKey, ids: readCheckedMedicationIds(storageKey) }));
  const checkedIds = checkedState.storageKey === storageKey ? checkedState.ids : readCheckedMedicationIds(storageKey);
  const completed = medications.filter((medication) => checkedIds.includes(medication.id)).length;
  const completion = medications.length ? Math.round((completed / medications.length) * 100) : 0;

  useEffect(() => {
    setCheckedState({ storageKey, ids: readCheckedMedicationIds(storageKey) });
  }, [storageKey]);

  useEffect(() => {
    if (checkedState.storageKey === storageKey) window.localStorage.setItem(storageKey, JSON.stringify(checkedState.ids));
  }, [checkedState, storageKey]);

  useEffect(() => {
    onCompletionChange(completion);
  }, [completion, onCompletionChange]);

  const toggleMedication = (medicationId: string): void => {
    const currentIds = checkedState.storageKey === storageKey ? checkedState.ids : readCheckedMedicationIds(storageKey);
    setCheckedState({
      storageKey,
      ids: currentIds.includes(medicationId) ? currentIds.filter((id) => id !== medicationId) : [...currentIds, medicationId],
    });
  };

  return (
    <section className="journey-panel treatment-panel" aria-labelledby="treatment-progress-title">
      <div className="journey-section-heading"><div><p className="eyebrow">{t('Your care plan')}</p><h2 id="treatment-progress-title">{t('Treatment progress')}</h2></div>{isMock && <span className="journey-demo-label">{t('Sample data')}</span>}</div>
      <div className="treatment-chart-row">
        <div className="treatment-pie-wrap">
          <ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={[{ name: t('Completed'), value: completion }, { name: t('Remaining'), value: 100 - completion }]} dataKey="value" innerRadius="72%" outerRadius="92%" startAngle={90} endAngle={-270} paddingAngle={2}><Cell fill="#168a70" /><Cell fill="#e6ece8" /></Pie><Tooltip formatter={(value) => [`${value}%`, t('Treatment progress')]} /></PieChart></ResponsiveContainer>
          <div className="treatment-pie-label"><strong>{completion}%</strong><span>{t('Complete')}</span></div>
        </div>
        <div className="treatment-legend"><span><i className="legend-complete" />{t('Completed')}</span><span><i className="legend-remaining" />{t('Remaining')}</span><p>{completed} / {medications.length} {t('medications taken')}</p></div>
      </div>
      <div className="treatment-medications"><h3>{t('Your medications')}</h3>
        {medications.length ? medications.map((medication) => <label className="treatment-medication-row" key={medication.id}>
          <span className="medication-icon"><Pill size={17} /></span><span className="medication-copy"><strong>{medication.name}</strong><small>{medication.dose} · {t(medication.schedule)}</small></span>
          <span className="medication-check"><input type="checkbox" checked={checkedIds.includes(medication.id)} onChange={() => toggleMedication(medication.id)} aria-label={`${t('Taken')}: ${medication.name}`} /><Check size={14} /></span>
        </label>) : <p className="journey-empty-note">{t('No medication recorded')}</p>}
      </div>
      <div className="treatment-stages"><h3>{t('Care pathway')}</h3>{treatmentStages.map((stage) => <div className="treatment-stage" key={stage.label}><div><span>{t(stage.label)}</span><strong>{stage.value}%</strong></div><div className="stage-track"><span style={{ width: `${stage.value}%` }} /></div></div>)}</div>
    </section>
  );
}