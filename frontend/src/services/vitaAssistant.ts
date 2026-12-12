import { getDoctors, getSpecialties, getStoredUser, isLoggedIn, type Doctor, type Specialty } from './api';

export type VitaAction = { type: 'open_booking' | 'open_login' | 'open_register' | 'filter_specialty'; specialty?: string; doctorName?: string };

export type VitaReply = { text: string; actions: VitaAction[] };

const MEDICAL_GUIDE: { keys: string[]; specialty: string; questions: string; advice: string }[] = [
  { keys: ['headache', 'صداع', 'راسي', 'migraine'], specialty: 'Neurology', questions: 'بقاله قد ايه؟ معاه دوخة ولا سخونية ولا زغللة؟ خدت مسكن؟', advice: 'اشرب ميه، ارتاح في مكان هادي، وقيس الضغط لو تقدر. لو الصداع شديد فجأة، أو معاه تنميل أو صعوبة في الكلام، روح طوارئ فوراً.' },
  { keys: ['heart', 'chest', 'قلب', 'صدري', 'نهجان', 'خفقان'], specialty: 'Cardiology', questions: 'الوجع بيجي مع مجهود ولا وانت مرتاح؟ بيسمع في دراعك الشمال أو رقبتك؟ عندك ضغط أو سكر؟', advice: 'متتجاهلش وجع الصدر. لو الوجع شديد أو مستمر أكتر من 10 دقايق، أو معاه عرق بارد ودوخة، كلم طوارئ فوراً.' },
  { keys: ['skin', 'جلد', 'حبوب', 'هرش', 'طفح'], specialty: 'Dermatology', questions: 'ظهر امتى؟ بيهرش ولا بيوجع؟ جربت كريم أو دوا؟', advice: 'متحكش فيه، ومتحطش كريم كورتيزون من نفسك. صورها لو بتتغير، والدكتور هيشوفها.' },
  { keys: ['bone', 'joint', 'ركبة', 'ضهر', 'عظم', 'مفصل', 'ظهر'], specialty: 'Orthopedics', questions: 'الوجع بعد خبطة ولا لوحده؟ بيزيد مع الحركة ولا بالليل؟', advice: 'ريح المفصل، كمادات تلج 15 دقيقة، ومتشيلش تقيل. لو مش قادر تدوس عليه، روح طوارئ.' },
  { keys: ['child', 'baby', 'ابني', 'بنتي', 'طفل', 'رضيع', 'سخونية', 'fever'], specialty: 'Pediatrics', questions: 'عنده كام سنة؟ السخونية كام؟ بياكل وبيشرب كويس؟', advice: 'تابع الحرارة، سوايل كتير، ومتديش مضاد حيوي من نفسك. لو طفل أقل من 3 شهور وسخن، روح دكتور فوراً.' },
  { keys: ['eye', 'عين', 'نظر', 'زغللة'], specialty: 'Ophthalmology', questions: 'الزغللة في عين واحدة ولا الاتنين؟ معاها صداع؟', advice: 'متدعكش عينك، ولو الزغللة فجأة أو معاها فقدان نظر، روح طوارئ.' },
  { keys: ['anxiety', 'stress', 'قلق', 'توتر', 'نفسي', 'اكتئاب', 'خايف', 'خايفة'], specialty: 'Psychiatry', questions: 'حاسس بكده بقالك قد ايه؟ بتنام كويس؟ فيه حاجة معينة مضايقاك؟', advice: 'اللي حاسس بيه حقيقي ومفهوم. خد نفس عميق، اكتب اللي مضايقك، وكلم حد بترتاحله. لو بتفكر تأذي نفسك، كلم حد فوراً أو روح طوارئ.' },
  { keys: ['stomach', 'بطن', 'معدة', 'قولون', 'ترجيع', 'اسهال'], specialty: 'Internal Medicine', questions: 'الوجع فين بالظبط؟ معاه ترجيع أو اسهال أو سخونية؟', advice: 'سوايل كتير، أكل خفيف، ومتاخدش مسكنات كتير على معدة فاضية. لو وجع شديد أو دم، روح طوارئ.' },
];

function detectLang(text: string): 'ar' | 'en' { return /[\u0600-\u06FF]/.test(text) ? 'ar' : 'en'; }
function includesAny(text: string, keys: string[]): boolean { const t = text.toLowerCase(); return keys.some((k) => t.includes(k)); }

export async function askVita(message: string, history: { role: string; content: string }[]): Promise<VitaReply> {
  const lang = detectLang(message);
  const ar = lang === 'ar';
  const [doctors, specialties] = await Promise.all([getDoctors(), getSpecialties()]);
  const user = getStoredUser();
  const loggedIn = isLoggedIn();
  const name = user?.full_name?.split(' ')[0] ?? null;
  const text = message.toLowerCase();
  const actions: VitaAction[] = [];

  const say = (en: string, arabic: string): string => ar ? arabic : en;
  const greeting = name ? (ar ? `أهلاً يا ${name}، ` : `Hi ${name}, `) : '';

  // 1. Booking intent
  if (includesAny(text, ['book', 'appointment', 'احجز', 'حجز', 'موعد', 'ميعاد', 'visit'])) {
    if (!loggedIn) {
      actions.push({ type: 'open_register' });
      return { text: greeting + say('To book, you need an account first. It takes 30 seconds. I opened Create account for you, then we can pick your doctor together.', 'عشان تحجز لازم أكاونت الأول، 30 ثانية بس. فتحتلك Create account، وبعدها نختار الدكتور سوا.'), actions };
    }
    const foundDoctor = doctors.find((d) => text.includes(d.name.toLowerCase()) || text.includes(d.name.split(' ').slice(-1)[0].toLowerCase()));
    const foundSpecialty = specialties.find((s) => text.includes(s.name.toLowerCase()));
    if (foundDoctor || foundSpecialty) {
      actions.push({ type: 'open_booking', specialty: foundSpecialty?.name, doctorName: foundDoctor?.name });
      return { text: greeting + say(`Perfect. I found ${foundDoctor ? foundDoctor.name : foundSpecialty?.name}. I opened booking for you, pick a time and confirm. Your name and email are already filled.`, `تمام. لقيت ${foundDoctor ? foundDoctor.name : foundSpecialty?.name}. فتحتلك الحجز، اختار المعاد ودوس Confirm. اسمك وإيميلك متسجلين already.`), actions };
    }
    actions.push({ type: 'open_booking' });
    return { text: greeting + say('Of course, let’s book. Tell me what do you feel, or pick a specialty: Cardiology, Dermatology, Neurology, Pediatrics... I opened booking for you, you can pick from there too.', 'أكيد، نحجز. قولي حاسس بإيه، أو اختار تخصص: قلب، جلدية، مخ وأعصاب، أطفال... فتحتلك الحجز، تقدر تختار من هناك برضه.'), actions };
  }

  // 2. Account / login / register
  if (includesAny(text, ['account', 'register', 'signup', 'sign up', 'login', 'log in', 'أكاونت', 'حساب', 'تسجيل', 'دخول'])) {
    if (loggedIn) return { text: greeting + say(`You are already logged in as ${user?.email}. You can book directly. Want me to open booking?`, `انت مسجل دخول already بـ ${user?.email}. تقدر تحجز على طول. تحب أفتحلك الحجز؟`), actions };
    actions.push({ type: 'open_register' });
    return { text: say('You are not logged in yet. I opened Create account for you. Just your name, email, and a password 8+ characters, then you can book.', 'انت لسه مش مسجل دخول. فتحتلك Create account. اسمك وإيميلك وباسورد 8 حروف على الأقل، وبعدها تحجز على طول.'), actions };
  }

  // 3. List doctors / specialties - real data from system
  if (includesAny(text, ['doctor', 'doctors', 'دكتور', 'دكاترة', 'أطباء', 'specialty', 'specialties', 'تخصص', 'تخصصات'])) {
    const list = doctors.slice(0, 6).map((d) => `• ${d.name} — ${d.specialty} — ${d.price} — ${d.rating}`).join('\n');
    const specs = specialties.slice(0, 8).map((s) => s.name).join('، ');
    return { text: greeting + say(`We have ${doctors.length} doctors in ${specialties.length} specialties: ${specs}.\n\nTop doctors:\n${list}\n\nTell me what do you feel and I will suggest the right one for you.`, `عندنا ${doctors.length} دكتور في ${specialties.length} تخصص: ${specs}.\n\nأهم الدكاترة:\n${list}\n\nقولي حاسس بإيه وأنا أرشحلك الأنسب.`), actions };
  }

  // 4. Price / cost
  if (includesAny(text, ['price', 'cost', 'fee', 'سعر', 'بكام', 'فلوس', 'تكلفة'])) {
    const found = doctors.find((d) => text.includes(d.name.toLowerCase()));
    if (found) return { text: say(`${found.name} — ${found.specialty} — ${found.price}. Want me to open booking with ${found.name}?`, `${found.name} — ${found.specialty} — ${found.price}. تحب أفتحلك حجز معاه؟`), actions };
    return { text: say('Prices are from EGP 350 to EGP 800 depending on doctor. Tell me which specialty or doctor, and I will tell you the exact price.', 'الأسعار من 350 لـ 800 جنيه حسب الدكتور. قولي التخصص أو الدكتور وأنا أقولك السعر بالظبط.'), actions };
  }

  // 5. Medical guidance - triage
  for (const guide of MEDICAL_GUIDE) {
    if (includesAny(text, guide.keys)) {
      const matches = doctors.filter((d) => d.specialty === guide.specialty).slice(0, 3);
      const names = matches.map((d) => `${d.name} — ${d.price}`).join('\n');
      actions.push({ type: 'filter_specialty', specialty: guide.specialty });
      return { text: greeting + say(`I hear you. Let me ask a couple quick things so I can guide you right: ${guide.questions}\n\nFor now: ${guide.advice}\n\nThis fits ${guide.specialty} best. Doctors:\n${names}\n\nWant me to open booking with one of them?\n\nThis is guidance only, not a diagnosis. If it gets worse, go to emergency or call a doctor.`, `سامعك. خليني أسألك سؤالين بسرعة عشان أوجهك صح: ${guide.questions}\n\nدلوقتي: ${guide.advice}\n\nده أقرب لـ ${guide.specialty}. الدكاترة:\n${names}\n\nتحب أفتحلك حجز مع واحد فيهم؟\n\nده إرشاد بس، مش تشخيص. لو تعبت أكتر، روح طوارئ أو كلم دكتور.`), actions };
    }
  }

  // 6. How it works / system info
  if (includesAny(text, ['how', 'works', 'ازاي', 'إزاي', 'what is vita', 'ايه فيتا', 'مين فيتا'])) {
    return { text: greeting + say('VITA is simple: 1) Tell me how you feel, 2) I suggest the right specialty and doctor, 3) You create an account in 30 seconds, 4) You pick a time and get a Booking Card with Confirmation Code. You can also browse doctors on the home page.', 'فيتا بسيطة: 1) تقولي حاسس بإيه، 2) أرشحلك التخصص والدكتور الصح، 3) تعمل أكاونت في 30 ثانية، 4) تختار معاد وتاخد كارت حجز فيه Confirmation Code. وتقدر تشوف الدكاترة في الصفحة الرئيسية.'), actions };
  }

  // 7. Fallback - natural, remembers history
  const lastUser = [...history].reverse().find((m) => m.role === 'user')?.content ?? '';
  return { text: greeting + say(`I’m here with you. Tell me a little more: what do you feel, or do you want to book, see doctors, or create an account? ${lastUser ? `You mentioned “${lastUser.slice(0, 40)}” before, want to continue from there?` : ''}`, `أنا معاك. قولي أكتر: حاسس بإيه، ولا عايز تحجز، ولا تشوف الدكاترة، ولا تعمل أكاونت؟ ${lastUser ? `انت قلت قبل كده “${lastUser.slice(0, 40)}”، تحب نكمل من هناك؟` : ''}`), actions };
}