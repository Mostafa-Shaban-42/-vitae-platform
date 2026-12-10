import { useState } from 'react';
import { ArrowDownRight, ArrowUpRight, Activity } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useLanguage } from '@/context/LanguageContext';
import type { VitalReading } from './types';

type VitalKey = 'bloodPressure' | 'glucose' | 'weight';
type VitalsChartProps = { readings: VitalReading[]; isMock: boolean };

const vitalOptions: Array<{ key: VitalKey; label: string; color: string; unit: string; normal: number }> = [
  { key: 'bloodPressure', label: 'Blood pressure', color: '#168a70', unit: 'mmHg', normal: 120 },
  { key: 'glucose', label: 'Blood glucose', color: '#2879bd', unit: 'mg/dL', normal: 100 },
  { key: 'weight', label: 'Weight', color: '#c99435', unit: 'kg', normal: 70 },
];

export default function VitalsChart({ readings, isMock }: VitalsChartProps) {
  const { t, lang } = useLanguage();
  const [activeKey, setActiveKey] = useState<VitalKey>('bloodPressure');
  const activeVital = vitalOptions.find((vital) => vital.key === activeKey) ?? vitalOptions[0];
  const sortedReadings = [...readings].sort((a, b) => a.date.localeCompare(b.date));
  const latest = sortedReadings[sortedReadings.length - 1];
  const previous = sortedReadings[sortedReadings.length - 2];
  const currentValue = latest?.[activeKey] ?? 0;
  const previousValue = previous?.[activeKey] ?? currentValue;
  const improved = currentValue <= previousValue;
  const changePercent = previousValue ? Math.round(Math.abs((currentValue - previousValue) / previousValue) * 100) : 0;
  const dateLocale = lang === 'ar' ? 'ar-EG' : 'en';
  const chartData = sortedReadings.map((reading) => ({
    ...reading,
    dateLabel: new Date(reading.date).toLocaleDateString(dateLocale, { month: 'short', year: '2-digit' }),
  }));

  return (
    <section className="journey-panel vitals-panel" aria-labelledby="vitals-chart-title">
      <div className="journey-section-heading">
        <div><p className="eyebrow">{t('Your health, over time')}</p><h2 id="vitals-chart-title">{t('Vital signs')}</h2></div>
        {isMock && <span className="journey-demo-label">{t('Sample data')}</span>}
      </div>
      <div className="vitals-tabs" role="tablist" aria-label={t('Vital sign charts')}>
        {vitalOptions.map((vital) => <button key={vital.key} role="tab" aria-selected={activeKey === vital.key} className={activeKey === vital.key ? 'active' : ''} onClick={() => setActiveKey(vital.key)}>{t(vital.label)}</button>)}
      </div>
      <div className="vitals-summary">
        <div><span className="vitals-summary-icon"><Activity size={18} /></span><span>{t('Latest reading')}</span><strong>{currentValue}<small> {activeVital.unit}</small></strong></div>
        <p className={improved ? 'vitals-change better' : 'vitals-change worse'}>
          {improved ? <ArrowDownRight size={18} /> : <ArrowUpRight size={18} />}
          {t('Improved by')} {changePercent}% {t('since last reading')}
        </p>
      </div>
      <div className="vitals-chart-wrap">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 16, right: 12, bottom: 4, left: 0 }}>
            <CartesianGrid stroke="#e8eeeb" strokeDasharray="3 5" vertical={false} />
            <XAxis dataKey="dateLabel" tick={{ fill: '#697873', fontSize: 11 }} axisLine={false} tickLine={false} />
            <YAxis domain={['auto', 'auto']} width={42} tick={{ fill: '#697873', fontSize: 11 }} axisLine={false} tickLine={false} />
            <Tooltip formatter={(value) => [`${value} ${activeVital.unit}`, t(activeVital.label)]} labelFormatter={(label) => `${t('Date')}: ${label}`} />
            <ReferenceLine y={activeVital.normal} stroke="#d84a4a" strokeDasharray="5 5" label={{ value: t('Reference'), fill: '#ba4545', fontSize: 10, position: 'insideTopRight' }} />
            <Line type="monotone" dataKey={activeKey} name={t(activeVital.label)} stroke={activeVital.color} strokeWidth={3} dot={{ r: 4, fill: '#fff', strokeWidth: 2, stroke: activeVital.color }} activeDot={{ r: 6 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}