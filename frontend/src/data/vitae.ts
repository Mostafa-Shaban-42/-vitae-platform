export type Service = {
  slug: string;
  eyebrow: string;
  title: string;
  summary: string;
  description: string;
  image: string;
  accent: string;
  details: string[];
};

export type Doctor = {
  id: string;
  name: string;
  professionalTitle?: string;
  specialty: string;
  specialtyArabic?: string;
  specialtyId?: string;
  branch: string;
  branchId?: string;
  clinicCity?: string;
  clinicAddress?: string;
  clinicPhone?: string;
  consultationFee?: number;
  followUpFee?: number;
  education?: string[];
  experienceYears?: number;
  photoUrl?: string;
  rating?: number;
  reviewCount?: number;
  gender?: 'male' | 'female';
  insuranceCompanies?: string[];
  languages: string[];
  initials: string;
  bio: string;
};

export type Insight = {
  slug: string;
  category: string;
  title: string;
  excerpt: string;
  readTime: string;
  image: string;
};

const symptomSpecialties: Record<string, string[]> = {
  Cardiology: ['chest pain', 'heart', 'palpitations', 'ضغط', 'القلب', 'ألم الصدر', 'خفقان'],
  Orthopedics: ['joint', 'bone', 'back pain', 'knee', 'مفاصل', 'عظام', 'ظهر', 'ركبة'],
  Pediatrics: ['child', 'baby', 'children', 'طفل', 'أطفال', 'رضيع'],
  Dermatology: ['skin', 'rash', 'acne', 'جلد', 'طفح', 'حبوب'],
  'OB-GYN': ['pregnancy', 'women', 'menstrual', 'حمل', 'نساء', 'دورة'],
  Dentistry: ['tooth', 'teeth', 'dental', 'أسنان', 'سن'],
  Ophthalmology: ['eye', 'vision', 'عين', 'نظر'],
  Neurology: ['headache', 'migraine', 'numbness', 'صداع', 'شقيقة', 'تنميل'],
  ENT: ['ear', 'nose', 'throat', 'أذن', 'أنف', 'حلق'],
  'Internal Medicine': ['fever', 'fatigue', 'stomach', 'حمى', 'إرهاق', 'معدة'],
};

export function matchesDoctorSearch(doctor: Doctor, search: string): boolean {
  const query = search.trim().toLocaleLowerCase();
  if (!query) return true;
  const terms = [doctor.name, doctor.specialty, doctor.specialtyArabic, doctor.professionalTitle, doctor.branch, doctor.bio].join(' ').toLocaleLowerCase();
  if (terms.includes(query)) return true;
  return Object.entries(symptomSpecialties).some(([specialty, aliases]) =>
    doctor.specialty.toLocaleLowerCase().includes(specialty.toLocaleLowerCase()) && aliases.some((alias) => alias.toLocaleLowerCase().includes(query) || query.includes(alias.toLocaleLowerCase())),
  );
}

export function getSpecialtiesForSearch(search: string): string[] {
  const query = search.trim().toLocaleLowerCase();
  if (!query) return [];
  return Object.entries(symptomSpecialties)
    .filter(([, aliases]) => aliases.some((alias) => alias.toLocaleLowerCase().includes(query) || query.includes(alias.toLocaleLowerCase())))
    .map(([specialty]) => specialty);
}

export const images = {
  hero: 'https://images.pexels.com/photos/18069423/pexels-photo-18069423.png?auto=compress&cs=tinysrgb&h=650&w=940',
  human: 'https://images.pexels.com/photos/10181451/pexels-photo-10181451.jpeg?auto=compress&cs=tinysrgb&h=650&w=940',
  arch: 'https://images.pexels.com/photos/18484445/pexels-photo-18484445.jpeg?auto=compress&cs=tinysrgb&h=650&w=940',
  sanctuary: 'https://images.pexels.com/photos/6640056/pexels-photo-6640056.jpeg?auto=compress&cs=tinysrgb&h=650&w=940',
};

export const chapterImages = {
  about: images.arch,
  philosophy: images.human,
  science: images.hero,
  patientExperience: images.sanctuary,
  facilities: 'https://images.pexels.com/photos/13580411/pexels-photo-13580411.jpeg?auto=compress&cs=tinysrgb&h=1200&w=1800',
  contact: 'https://images.pexels.com/photos/10182516/pexels-photo-10182516.jpeg?auto=compress&cs=tinysrgb&h=1200&w=1800',
  doctors: 'https://images.pexels.com/photos/10182516/pexels-photo-10182516.jpeg?auto=compress&cs=tinysrgb&h=1200&w=1800',
  doctor: 'https://images.pexels.com/photos/13580411/pexels-photo-13580411.jpeg?auto=compress&cs=tinysrgb&h=1200&w=1800',
  insights: images.human,
  booking: 'https://images.pexels.com/photos/18484445/pexels-photo-18484445.jpeg?auto=compress&cs=tinysrgb&h=1200&w=1800',
};

export const services: Service[] = [
  {
    slug: 'precision-medicine',
    eyebrow: 'Your biology, understood',
    title: 'Precision Medicine',
    summary: 'A closer reading of your unique biology, translated into decisions that feel personal.',
    description: 'We bring together advanced diagnostics, thoughtful interpretation and a clear plan that respects the person behind every result.',
    image: images.hero,
    accent: 'gold',
    details: ['Deep diagnostic review', 'Personalised health mapping', 'Clinician-led interpretation'],
  },
  {
    slug: 'preventive-health',
    eyebrow: 'A little earlier, a lot kinder',
    title: 'Preventive Health',
    summary: 'See the quiet signals earlier, with a plan built around your everyday life.',
    description: 'Preventive care is a conversation over time. We help you understand what matters now and what deserves attention next.',
    image: images.human,
    accent: 'green',
    details: ['Comprehensive screening', 'Risk-aware planning', 'Ongoing clinical guidance'],
  },
  {
    slug: 'health-programs',
    eyebrow: 'Evidence for everyday health',
    title: 'Health Programs',
    summary: 'Evidence-based care for a healthier, more capable life.',
    description: 'A considered programme that brings together measurable health, restorative habits and the right specialists at the right time.',
    image: images.sanctuary,
    accent: 'cream',
    details: ['Baseline health assessment', 'Progressive care pathways', 'Longitudinal reviews'],
  },
  {
    slug: 'compassionate-care',
    eyebrow: 'Medicine, made human',
    title: 'Compassionate Care',
    summary: 'World-class medicine delivered with time, clarity and genuine attention.',
    description: 'When care is complex, the experience around it matters. Our teams make space for questions, context and the whole human story.',
    image: images.arch,
    accent: 'dark',
    details: ['Dedicated care coordination', 'Multidisciplinary support', 'Quiet, considered environments'],
  },
];

const demoDoctorData: Array<[string, string, string, 'male' | 'female', number, number, number, string[], string]> = [
  ['Dr. Ahmed Hassan', 'Cardiology', 'قلب', 'male', 600, 4.8, 126, ['Allianz', 'AXA'], 'Zamalek'],
  ['Dr. Salma El-Sayed', 'Cardiology', 'قلب', 'female', 650, 4.9, 94, ['MetLife', 'AXA'], 'Cairo'],
  ['Dr. Yasser Amin', 'Cardiology', 'قلب', 'male', 700, 4.7, 81, ['Allianz', 'MetLife'], 'Zamalek'],
  ['Dr. Mona Khalil', 'Orthopedics', 'عظام', 'female', 550, 4.8, 113, ['Allianz', 'AXA'], 'Cairo'],
  ['Dr. Omar Farouk', 'Orthopedics', 'عظام', 'male', 600, 4.6, 76, ['MetLife'], 'Zamalek'],
  ['Dr. Rami Fouad', 'Orthopedics', 'عظام', 'male', 700, 4.9, 88, ['Allianz', 'MetLife'], 'Cairo'],
  ['Dr. Karim Adel', 'Internal Medicine', 'باطنة', 'male', 450, 4.7, 139, ['AXA', 'MetLife'], 'Zamalek'],
  ['Dr. Nour El-Din', 'Internal Medicine', 'باطنة', 'female', 500, 4.8, 101, ['Allianz', 'AXA'], 'Cairo'],
  ['Dr. Dina Saeed', 'Internal Medicine', 'باطنة', 'female', 550, 4.6, 67, ['MetLife'], 'Zamalek'],
  ['Dr. Laila Mansour', 'Pediatrics', 'أطفال', 'female', 500, 4.9, 182, ['Allianz', 'MetLife'], 'Cairo'],
  ['Dr. Youssef Samir', 'Pediatrics', 'أطفال', 'male', 550, 4.7, 96, ['AXA'], 'Zamalek'],
  ['Dr. Amr Hany', 'Pediatrics', 'أطفال', 'male', 600, 4.8, 73, ['Allianz', 'AXA'], 'Cairo'],
  ['Dr. Hala Ibrahim', 'Dermatology', 'جلدية', 'female', 500, 4.9, 154, ['Allianz', 'AXA', 'MetLife'], 'Zamalek'],
  ['Dr. Tarek Nabil', 'Dermatology', 'جلدية', 'male', 600, 4.5, 58, ['MetLife'], 'Cairo'],
  ['Dr. Sara Mahmoud', 'OB-GYN', 'نساء وتوليد', 'female', 700, 4.9, 167, ['Allianz', 'MetLife'], 'Zamalek'],
  ['Dr. Aya Hassan', 'OB-GYN', 'نساء وتوليد', 'female', 750, 4.8, 121, ['AXA', 'MetLife'], 'Cairo'],
  ['Dr. Mostafa Ali', 'Dentistry', 'أسنان', 'male', 400, 4.7, 109, ['Allianz', 'AXA'], 'Zamalek'],
  ['Dr. Farah Adel', 'Dentistry', 'أسنان', 'female', 450, 4.9, 143, ['MetLife', 'AXA'], 'Cairo'],
  ['Dr. Hossam El-Shenawy', 'Ophthalmology', 'عيون', 'male', 600, 4.8, 92, ['Allianz', 'MetLife'], 'Zamalek'],
  ['Dr. Dina Kamal', 'Ophthalmology', 'عيون', 'female', 650, 4.7, 86, ['AXA'], 'Cairo'],
  ['Dr. Mahmoud El-Safty', 'Neurology', 'مخ وأعصاب', 'male', 750, 4.9, 77, ['Allianz', 'AXA'], 'Zamalek'],
  ['Dr. Rania Fathy', 'Neurology', 'مخ وأعصاب', 'female', 800, 4.8, 69, ['MetLife', 'AXA'], 'Cairo'],
  ['Dr. Khaled Mostafa', 'ENT', 'أنف وأذن وحنجرة', 'male', 500, 4.6, 84, ['Allianz'], 'Zamalek'],
  ['Dr. Mariam Adel', 'ENT', 'أنف وأذن وحنجرة', 'female', 550, 4.9, 132, ['Allianz', 'MetLife'], 'Cairo'],
];

export const demoDoctors: Doctor[] = demoDoctorData.map(([name, specialty, specialtyArabic, gender, consultationFee, rating, reviewCount, insuranceCompanies, branch], index) => ({
  id: `demo-${index + 1}`,
  name,
  professionalTitle: 'Specialist',
  specialty,
  specialtyArabic,
  branch,
  education: [`Demo qualification in ${specialty}`],
  experienceYears: 5 + (index % 16),
  consultationFee,
  rating,
  reviewCount,
  gender,
  insuranceCompanies,
  languages: ['English', 'العربية'],
  initials: name.split(/\s+/).filter((part) => part !== 'Dr.').slice(0, 2).map((part) => part[0]).join('').toUpperCase(),
  bio: `Demo ${specialty} profile for local testing in ${branch}, Cairo. Credentials and review figures are not verified.`,
}));

export const insights: Insight[] = [
  {
    slug: 'the-art-of-noticing',
    category: 'The human side of health',
    title: 'The art of noticing what your body is telling you',
    excerpt: 'A gentler approach to the signals that arrive before a diagnosis has a name.',
    readTime: '6 min read',
    image: images.human,
  },
  {
    slug: 'responsible-ai-in-care',
    category: 'Science & responsibility',
    title: 'Why the most useful intelligence still needs a human voice',
    excerpt: 'How we think about responsible AI when the subject is someone’s life.',
    readTime: '8 min read',
    image: images.hero,
  },
  {
    slug: 'a-healthier-tomorrow',
    category: 'Health & wellbeing',
    title: 'Designing a healthier tomorrow from today’s choices',
    excerpt: 'Making choices today with an eye towards a healthier, more fulfilling tomorrow.',
    readTime: '5 min read',
    image: images.arch,
  },
];

export const navItems = [
  { label: 'Science', href: '/science' },
  { label: 'Care', href: '/patient-experience' },
  { label: 'Health Programs', href: '/services/health-programs' },
  { label: 'Our Story', href: '/about' },
];
