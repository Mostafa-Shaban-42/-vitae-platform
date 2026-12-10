export type JourneyVisit = {
  id: string;
  date: string;
  doctor: string;
  specialty: string;
  diagnosis: string;
  medications: string[];
  status: 'completed' | 'upcoming' | 'cancelled' | 'missed';
};

export type VitalReading = {
  date: string;
  bloodPressure: number;
  glucose: number;
  weight: number;
};

export type PatientMedication = {
  id: string;
  name: string;
  dose: string;
  schedule: string;
};

export type LabComparison = {
  id: string;
  name: string;
  oldValue: number;
  newValue: number;
  unit: string;
  state: 'improved' | 'stable' | 'worsened';
};

export type PatientAppointment = {
  id: string;
  doctor: string;
  specialty: string;
  date: string;
  location: string;
  status: string;
};