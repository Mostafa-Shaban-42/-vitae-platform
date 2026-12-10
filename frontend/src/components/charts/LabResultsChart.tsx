import { Download } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useLanguage } from '@/context/LanguageContext';
import type { LabComparison } from './types';

type LabResultsChartProps = { results: LabComparison[]; isMock: boolean };

export default function LabResultsChart({ results, isMock }: LabResultsChartProps) {
  const { t } = useLanguage();
  const chartData = results.map((result) => ({ ...result, oldLabel: t('Before'), newLabel: t('After') }));
  return (
    <section className="journey-panel labs-panel" aria-labelledby="lab-results-title">
      <div className="journey-section-heading"><div><p className="eyebrow">{t('Measured change')}</p><h2 id="lab-results-title">{t('Lab results')}</h2></div>{isMock && <span className="journey-demo-label">{t('Sample data')}</span>}</div>
      <div className="labs-chart-wrap"><ResponsiveContainer width="100%" height="100%"><BarChart data={chartData} margin={{ top: 12, right: 8, bottom: 4, left: 0 }}><CartesianGrid stroke="#e8eeeb" strokeDasharray="3 5" vertical={false} /><XAxis dataKey="name" tick={{ fill: '#697873', fontSize: 11 }} axisLine={false} tickLine={false} /><YAxis tick={{ fill: '#697873', fontSize: 11 }} axisLine={false} tickLine={false} /><Tooltip formatter={(value, key, item) => [`${value} ${item.payload.unit}`, t(String(key))]} /><Bar dataKey="oldValue" name={t('Before')} radius={[4, 4, 0, 0]}>{chartData.map((item) => <Cell key={item.id} fill="#9aa7a1" />)}</Bar><Bar dataKey="newValue" name={t('After')} radius={[4, 4, 0, 0]}>{chartData.map((item) => <Cell key={item.id} fill={item.state === 'improved' ? '#168a70' : item.state === 'stable' ? '#82918a' : '#d45555'} />)}</Bar></BarChart></ResponsiveContainer></div>
      <div className="lab-result-list">{results.map((result) => <article className="lab-result-row" key={result.id}><div><strong>{t(result.name)}</strong><span>{t('Before')} <b>{result.oldValue} {result.unit}</b><span aria-hidden="true"> → </span>{t('After')} <b>{result.newValue} {result.unit}</b></span></div><span className={'lab-state lab-' + result.state}>{t(result.state === 'improved' ? 'Improved' : result.state === 'stable' ? 'Stable' : 'Worsened')}</span></article>)}</div>
      <button className="journey-secondary-button" onClick={() => window.alert(t('PDF download is not available yet.'))}><Download size={16} />{t('Download lab result PDF')}</button>
    </section>
  );
}