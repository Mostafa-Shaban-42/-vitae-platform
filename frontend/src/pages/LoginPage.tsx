import { useEffect, useState } from 'react';
import { ArrowRight, Eye, EyeOff } from 'lucide-react';
import { login } from '@/services/api';

export default function LoginPage() {
  const [showPassword, setShowPassword] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  // كل مرة تدخل صفحة الدخول، بنمسح الجلسة القديمة
  // يعني لازم تدخل الإيميل والباسورد من جديد كل مرة، مفيش دخول تلقائي
  useEffect(() => {
    localStorage.removeItem('token');
    localStorage.removeItem('vitae_user');
  }, []);

  const submit = async (event: React.FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setError('');
    const cleanEmail = email.trim();
    if (!cleanEmail || !password) {
      setError('من فضلك اكتب الإيميل وكلمة المرور للمتابعة.');
      return;
    }
    setLoading(true);
    try {
      await login(cleanEmail, password);
      window.location.href = '/admin';
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'تعذر تسجيل الدخول.';
      if (msg.includes('جلستك')) setError(msg);
      else if (msg.toLowerCase().includes('invalid') || msg.toLowerCase().includes('incorrect') || msg.toLowerCase().includes('not found') || msg.toLowerCase().includes('unauthorized')) {
        setError('عذراً، الإيميل أو كلمة المرور غير صحيحة. من فضلك راجع بياناتك وحاول مرة أخرى.');
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  };

  return <div className="auth-page"><div className="auth-visual"><div className="auth-brand"><span className="brand-mark">V</span><span className="brand-name">VITA</span></div><div><div className="eyebrow eyebrow-light">VITA HEALTHCARE · EST. 2026</div><h1>Care begins with feeling safe.</h1><p>One calm place for your health, your questions, and your next kind step.</p></div></div><div className="auth-form-wrap"><a className="auth-back" href="/">Back to VITA</a><div className="login-modal auth-form-card"><div className="eyebrow">VITA · WELCOME BACK</div><h2>Good to see you again.</h2><p className="modal-muted">Your care, all in one calm place.</p>{error && <div className="auth-error">{error}</div>}<form onSubmit={(event) => void submit(event)}><label>Email address<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" required autoComplete="email" /></label><label>Password<div className="password-field"><input type={showPassword ? 'text' : 'password'} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Your password" required autoComplete="current-password" /><button type="button" onClick={() => setShowPassword(!showPassword)} aria-label={showPassword ? 'Hide password' : 'Show password'}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div></label><button className="button login-submit" type="submit" disabled={loading}>{loading ? 'Please wait...' : <>Continue <ArrowRight size={16} /></>}</button></form><p className="form-footnote">A quiet space to manage the details of care.</p><p className="auth-hint">For admin access, please sign in with your admin email and password every time. Your session ends when you leave this page.</p></div></div></div>;
}