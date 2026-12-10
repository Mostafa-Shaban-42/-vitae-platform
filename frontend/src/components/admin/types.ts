import type { Doctor } from '@/data/vitae';
import type { AdminAppointment } from '@/services/api/client';

export type RevenuePoint = { date: string; revenue: number };
export type SpecialtyRevenue = { specialty: string; revenue: number };
export type BookingDay = { date: string; completed: number; cancelled: number; upcoming: number };
export type DoctorPerformance = Doctor & { appointmentCount: number; active: boolean };
export type BookingRecord = AdminAppointment & { doctorName: string; specialty: string; fee: number };