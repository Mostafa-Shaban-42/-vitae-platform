import { FormEvent, useState } from 'react';
import { Check, LoaderCircle } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';

export default function Waitlist() {
  const { t } = useLanguage();
  const [phone, setPhone] = useState('');
  const [done, setDone] = useState(false);
  const [loading, setLoading] = useState(false);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setLoading(true);
    window.setTimeout(() => { setLoading(false); setDone(true); }, 500);
  };
  return <div className="booking-page page-width"><div className="booking-heading"><p className="eyebrow">{t('Priority care')}</p><h1>{t('Join the')}<br /><em>{t('waitlist.')}</em></h1><p>{t('Add your number and our team will guide you when a suitable appointment becomes available.')}</p></div>
    <form className="booking-form" onSubmit={submit}><div className="form-step"><h2>{t('We’ll keep you')}<br /><em>{t('in mind.')}</em></h2><label>{t('Phone number')}<input value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="+201012345678" required pattern="\\+[1-9][0-9]{7,14}" /></label>{done && <p className="form-note"><Check size={16} /> {t('تمام، اتسجلنا عندنا. هنتواصل معاك قريب ولا يهمك.')}</p>}<button className="button button-dark" disabled={loading || done}>{loading ? <><LoaderCircle className="spin" size={17} /> {t('Saving')}</> : <>{t('Join waitlist')} <Check size={17} /></>}</button></div></form>
  </div>;
}
