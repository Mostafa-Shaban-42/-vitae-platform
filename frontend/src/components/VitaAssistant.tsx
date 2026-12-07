import { FormEvent, useEffect, useRef, useState } from 'react';
import { Bot, Send, X } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { api } from '@/services/api/client';
import { useLocation, useNavigate } from 'react-router-dom';

type ChatMessage = { role: 'user' | 'assistant'; text: string; actions?: string[] };

export default function VitaAssistant() {
  const { lang } = useLanguage();
  const location = useLocation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [typing, setTyping] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const endRef = useRef<HTMLDivElement>(null);
  const quick = lang === 'ar'
    ? ['احجز موعد', 'شوف الدكاترة', 'مواعيد العيادة', 'أسعار الكشف']
    : ['Book appointment', 'View doctors', 'Clinic hours', 'Consultation fees'];

  useEffect(() => {
    const saved = localStorage.getItem('vita-assistant-history');
    if (saved) {
      try { setMessages(JSON.parse(saved)); } catch { setMessages([]); }
    }
  }, []);

  useEffect(() => {
    localStorage.setItem('vita-assistant-history', JSON.stringify(messages));
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, typing]);

  const send = async (text: string) => {
    const clean = text.trim();
    if (!clean) {
      setMessages((current) => [...current, { role: 'assistant', text: lang === 'ar' ? 'اكتبلي بس انت عايز تحجز مع أنهو تخصص؟ باطنة ولا قلب ولا عظام؟ وأنا هكمل معاك' : 'Tell me which specialty you need: internal medicine, cardiology or orthopedics.' }]);
      return;
    }
    setMessages((current) => [...current, { role: 'user', text: clean }]);
    setInput('');
    setTyping(true);
    try {
      const isAdmin = location.pathname.startsWith('/admin') || location.pathname.startsWith('/portal');
      const result = await api.assistantChat(clean, { admin: isAdmin, page: location.pathname });
      setMessages((current) => [...current, { role: 'assistant', text: result.reply, actions: result.suggested_actions }]);
    } catch {
      setMessages((current) => [...current, { role: 'assistant', text: lang === 'ar' ? 'حصلت مشكلة صغيرة عندنا، ولا يهمك، جرب تاني بعد دقيقة وأنا معاك' : 'A small issue happened on our side. Please try again shortly.' }]);
    } finally {
      setTyping(false);
    }
  };

  const act = (action: string) => {
    if (action.includes('احجز موعد') || action.toLowerCase().includes('book')) {
      navigate('/booking');
      setOpen(false);
      return;
    }
    if (action.includes('دكاترة') || action.toLowerCase().includes('doctor')) {
      navigate('/doctors');
      setOpen(false);
      return;
    }
    void send(action);
  };

  const submit = (event: FormEvent) => { event.preventDefault(); void send(input); };

  return <>
    {open && <section className="vita-assistant" aria-label="VITA Assistant">
      <header><div><strong>{lang === 'ar' ? 'مساعد VITA' : 'VITA Assistant'}</strong><span><i />{lang === 'ar' ? 'أونلاين' : 'Online'}</span></div><button type="button" onClick={() => setOpen(false)} aria-label="Close"><X size={18} /></button></header>
      <div className="vita-chat">
        {messages.length === 0 && <div className="vita-welcome"><span><Bot size={21} /></span><p>{lang === 'ar' ? 'أهلاً بيك، أنا مساعد VITA. تحب أساعدك في إيه؟' : 'Hello, I’m the VITA assistant. How can I help?'}</p></div>}
        {messages.map((message, index) => <div key={index} className={'vita-message ' + message.role}><p>{message.text}</p>{message.actions && <div className="vita-actions">{message.actions.map((action) => <button type="button" key={action} onClick={() => act(action)}>{action}</button>)}</div>}</div>)}
        {typing && <div className="vita-message assistant"><p className="vita-typing">•••</p></div>}<div ref={endRef} />
      </div>
      <div className="vita-quick">{quick.map((item) => <button type="button" key={item} onClick={() => act(item)}>{item}</button>)}</div>
      <form onSubmit={submit}><input value={input} onChange={(event) => setInput(event.target.value)} placeholder={lang === 'ar' ? 'اكتب رسالتك...' : 'Type your message...'} /><button type="submit" aria-label="Send"><Send size={17} /></button></form>
    </section>}
    <button type="button" className="vita-assistant-button" onClick={() => setOpen((current) => !current)} aria-label="Open VITA Assistant"><span>V</span><i /></button>
  </>;
}
