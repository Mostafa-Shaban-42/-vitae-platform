import { useState } from 'react';
import DoctorManager from '@/components/admin/DoctorManager';
import './AdminDashboard.css';

type Props = {
  focus?: 'doctors' | 'overview' | 'bookings';
};

const mockStats = {
  revenueMonth: 312000,
  revenueWeek: 78400,
  revenueToday: 12450,
  bookingsToday: 42,
  doctorsActive: 18,
  patientsTotal: 1240,
};

const mockRevenue = [
  { day: 'السبت', revenue: 8200 },
  { day: 'الأحد', revenue: 9400 },
  { day: 'الاثنين', revenue: 11200 },
  { day: 'الثلاثاء', revenue: 9800 },
  { day: 'الأربعاء', revenue: 12450 },
  { day: 'الخميس', revenue: 13800 },
  { day: 'الجمعة', revenue: 7600 },
];

const mockBookings = [
  { id: 1, patient: 'أحمد محمد', doctor: 'د. سارة أحمد - قلب', date: 'اليوم', time: '10:00 ص', status: 'مؤكد', price: 350 },
  { id: 2, patient: 'منى علي', doctor: 'د. خالد حسن - أسنان', date: 'اليوم', time: '11:30 ص', status: 'قادم', price: 400 },
  { id: 3, patient: 'يوسف كريم', doctor: 'د. نور الهدى - جلدية', date: 'اليوم', time: '1:00 م', status: 'مكتمل', price: 300 },
];

export default function AdminDashboard({ focus }: Props) {
  const [activeTab, setActiveTab] = useState<'overview' | 'doctors' | 'bookings'>(focus === 'doctors' ? 'doctors' : 'overview');

  return (
    <div className="admin-page">
      <div className="admin-hero">
        <h1>قلب VITA النابض اليوم ❤️</h1>
        <p>كل رقم هنا هو مريض ارتاح، وكل حجز هو قصة جديدة بدأت</p>
      </div>

      <div className="admin-stats">
        <div className="stat-card"><span>💰</span><h3>{mockStats.revenueMonth.toLocaleString()} ج.م</h3><p>إيراد هذا الشهر</p><small>اليوم، VITA ساعدت {mockStats.bookingsToday} مريض</small></div>
        <div className="stat-card"><span>📅</span><h3>{mockStats.bookingsToday} حجز</h3><p>حجوزات اليوم</p><small>{mockStats.bookingsToday} حكاية جديدة بدأت النهاردة</small></div>
        <div className="stat-card"><span>👨‍⚕️</span><h3>{mockStats.doctorsActive} دكتور</h3><p>دكاترة نشطين</p><small>دكاترة بيحملوا الأمل</small></div>
        <div className="stat-card"><span>❤️</span><h3>{mockStats.patientsTotal.toLocaleString()} مريض</h3><p>إجمالي المرضى</p><small>قلب وثق فينا</small></div>
      </div>

      <div className="admin-tabs">
        <button className={activeTab === 'overview' ? 'active' : ''} onClick={() => setActiveTab('overview')}>نظرة عامة</button>
        <button className={activeTab === 'doctors' ? 'active' : ''} onClick={() => setActiveTab('doctors')}>الدكاترة - أبطالنا</button>
        <button className={activeTab === 'bookings' ? 'active' : ''} onClick={() => setActiveTab('bookings')}>الحجوزات والكشوفات</button>
      </div>

      {activeTab === 'overview' && (
        <>
          <div className="admin-chart-card">
            <h2>كيف تنمو VITA؟ - إيراد آخر 7 أيام</h2>
            <div className="bar-chart">
              {mockRevenue.map((item) => (
                <div key={item.day} className="bar-item">
                  <div className="bar" style={{ height: `${(item.revenue / 14000) * 140}px` }}><span>{item.revenue.toLocaleString()}</span></div>
                  <p>{item.day}</p>
                </div>
              ))}
            </div>
            <div className="revenue-summary">
              <span>إيراد اليوم: <b>{mockStats.revenueToday.toLocaleString()} ج.م</b></span>
              <span>هذا الأسبوع: <b>{mockStats.revenueWeek.toLocaleString()} ج.م</b></span>
            </div>
          </div>
          <div className="admin-table-card">
            <h2>حكايات اليوم - الكشوفات</h2>
            <table><thead><tr><th>المريض</th><th>الدكتور</th><th>اليوم</th><th>الوقت</th><th>الحالة</th><th>المبلغ</th></tr></thead>
            <tbody>{mockBookings.map((b) => (<tr key={b.id}><td>{b.patient}</td><td>{b.doctor}</td><td>{b.date}</td><td>{b.time}</td><td>{b.status}</td><td>{b.price} ج.م</td></tr>))}</tbody></table>
          </div>
        </>
      )}

      {activeTab === 'doctors' && <DoctorManager />}

      {activeTab === 'bookings' && (
        <div className="admin-table-card">
          <h2>كل الحجوزات والكشوفات والفلوس</h2>
          <table><thead><tr><th>المريض</th><th>الدكتور</th><th>اليوم</th><th>الوقت</th><th>الحالة</th><th>المبلغ</th></tr></thead>
          <tbody>{mockBookings.map((b) => (<tr key={b.id}><td>{b.patient}</td><td>{b.doctor}</td><td>{b.date}</td><td>{b.time}</td><td>{b.status}</td><td>{b.price} ج.م</td></tr>))}</tbody></table>
        </div>
      )}
    </div>
  );
}