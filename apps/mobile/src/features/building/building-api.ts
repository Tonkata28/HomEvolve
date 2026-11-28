import { api } from '../../lib/api-client';
import { locale, t } from '../../strings';

/** Shapes from the "Сграда" endpoints (apps/api/app/buildings/units.py). */

export type UnitRelation = 'OWNER' | 'TENANT' | 'RESIDENT';

/** ЗУЕС чл. 7, ал. 2, т. 1: what the unit is used for. */
export type UnitPurpose =
  'APARTMENT' | 'STUDIO' | 'OFFICE' | 'SHOP' | 'GARAGE' | 'STORAGE' | 'OTHER';

export interface MyUnit {
  id: string;
  number: string;
  floor: number;
  purpose: UnitPurpose | null;
  areaM2: number | null;
  idealParts: number | null;
  entrance: string;
  relation: UnitRelation;
}

export interface MyUnits {
  units: MyUnit[];
  pending: { requestId: string; number: string; entrance: string; role: string }[];
  unitCount: number;
}

export interface UnitPerson {
  name: string;
  me: boolean;
  hasAccount: boolean;
  since: string;
  livesHere: boolean;
}

export interface UnitDetail {
  id: string;
  number: string;
  floor: number;
  purpose: UnitPurpose | null;
  areaM2: number | null;
  idealParts: number | null;
  entrance: string;
  owners: UnitPerson[];
  household: UnitPerson[];
  tenants: UnitPerson[];
  isOwner: boolean;
  canManage: boolean;
  joinCode: string | null;
}

export interface About {
  name: string;
  address: string;
  city: string;
  photoUrl: string | null;
  canManage: boolean;
  entranceCount: number;
  floorCount: number;
  unitCount: number;
  entrances: { name: string; units: number; floors: number; areaM2: number; idealParts: number }[];
  managers: { name: string; userId: string | null; entrances: string[] }[];
}

export interface RegisterUnit {
  id: string;
  number: string;
  floor: number;
  entrance: string;
  owners: string[];
  confirmedOwners: number;
  needsCheck: boolean;
  idealParts: number | null;
  condominiumId: string | null;
}

export const buildingKey = (buildingId: string) => ['building', buildingId] as const;

export const fetchMyUnits = (buildingId: string) =>
  api<MyUnits>('GET', `/buildings/${buildingId}/my-units`);
export const fetchUnit = (unitId: string) => api<UnitDetail>('GET', `/units/${unitId}`);
export const fetchAbout = (buildingId: string) =>
  api<About>('GET', `/buildings/${buildingId}/about`);
export const fetchRegister = (buildingId: string) =>
  api<{ units: RegisterUnit[]; idealPartsTotals: Record<string, number> }>(
    'GET',
    `/buildings/${buildingId}/register`,
  );

export interface UnitBookInput {
  purpose: UnitPurpose | null;
  areaM2: number | null;
  idealParts: number | null;
  reason?: string | null;
}
export const editUnitBook = (unitId: string, body: UnitBookInput) =>
  api<UnitDetail>('PUT', `/units/${unitId}/book`, body);

/** 3.8 → "3,80 %", 78.4 → "78,4 м²" (Bulgarian decimal comma). */
export const idealPartsText = (value: number) =>
  `${value.toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 3 })} %`;
export const areaText = (value: number) =>
  `${value.toLocaleString(locale, { maximumFractionDigits: 2 })} ${t.extra.squareMetres}`;

export interface BuildingPerson {
  name: string;
  userId: string | null;
  relation: UnitRelation;
  unitId: string;
  unit: string;
  entrance: string;
}

export interface Device {
  id: string;
  name: string;
  entrance: string;
  online: boolean;
  allowed: number;
}

export type SupportCategory = 'LIFT' | 'DOORS' | 'EMERGENCY' | 'OTHER';

export interface SupportContact {
  id: string;
  category: SupportCategory;
  name: string;
  note: string;
  phone: string | null;
}

export type SupportContactInput = Omit<SupportContact, 'id'> & { reason?: string | null };

export type ChangeAction =
  | 'OWNER_CONFIRMED'
  | 'TENANT_CONFIRMED'
  | 'REQUEST_REJECTED'
  | 'CONTACT_ADDED'
  | 'CONTACT_CHANGED'
  | 'CONTACT_REMOVED'
  | 'MANAGER_INVITED'
  | 'MANAGER_JOINED';

export interface ChangeEntry {
  id: string;
  action: ChangeAction | string;
  subject: string;
  author: string;
  reason: string | null;
  at: string;
}

export const fetchHistory = (buildingId: string) =>
  api<{ changes: ChangeEntry[] }>('GET', `/buildings/${buildingId}/history`);

export const fetchPeople = (buildingId: string) =>
  api<{ people: BuildingPerson[] }>('GET', `/buildings/${buildingId}/people`);
export const fetchDevices = (buildingId: string) =>
  api<{ devices: Device[]; entrancesWithoutDevice: string[] }>(
    'GET',
    `/buildings/${buildingId}/devices`,
  );
export const fetchSupportContacts = (buildingId: string) =>
  api<{ contacts: SupportContact[]; canEdit: boolean }>(
    'GET',
    `/buildings/${buildingId}/support-contacts`,
  );
export const addSupportContact = (buildingId: string, body: SupportContactInput) =>
  api<SupportContact>('POST', `/buildings/${buildingId}/support-contacts`, body);
export const editSupportContact = (id: string, body: SupportContactInput) =>
  api<SupportContact>('PUT', `/support-contacts/${id}`, body);
export const deleteSupportContact = (id: string, reason?: string | null) =>
  api<void>(
    'DELETE',
    `/support-contacts/${id}${reason?.trim() ? `?reason=${encodeURIComponent(reason.trim())}` : ''}`,
  );

/** "Мария Иванова" → "МИ". */
export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]!.toUpperCase())
    .join('');
}

// ── the dossier of a unit (ЗУЕС чл. 7): people with month of birth, animals, time away, usage ──

export type UnitUsage = 'LIVED_IN' | 'EMPTY' | 'SHORT_STAY' | 'BUSINESS';
export type AnimalKind = 'DOG' | 'CAT' | 'OTHER';

export interface DossierPerson {
  id: string;
  name: string;
  relation: 'OWNER' | 'RESIDENT' | 'TENANT';
  hasAccount: boolean;
  me: boolean;
  since: string;
  birthMonth: string | null; // "2019-04"
  underSix: boolean;
  livesHere: boolean;
  kind: 'PERSON' | 'COMPANY';
  eik: string | null;
  email: string | null;
  representative: string | null;
}

export interface Dossier {
  unitId: string;
  usage: UnitUsage;
  usageMultiplier: number | null;
  agreements: string | null;
  people: DossierPerson[];
  animals: { id: string; kind: AnimalKind; name: string | null; passport: string | null }[];
  absences: { id: string; personId: string; person: string; fromMonth: string; toMonth: string }[];
  countedPeople: number;
  countedWithAnimals: number;
  canEdit: boolean;
  canManage: boolean;
}

export const dossierKey = (unitId: string) => ['dossier', unitId] as const;
export const fetchDossier = (unitId: string) => api<Dossier>('GET', `/units/${unitId}/dossier`);
export const addHousehold = (
  unitId: string,
  body: {
    fullName: string;
    birthMonth: string;
    relation: 'RESIDENT' | 'TENANT';
    reason?: string | null;
  },
) => api<Dossier>('POST', `/units/${unitId}/household`, body);
export const editPerson = (
  unitId: string,
  personId: string,
  body: { birthMonth?: string | null; livesHere?: boolean | null; reason?: string | null },
) => api<Dossier>('PUT', `/units/${unitId}/people/${personId}`, body);
export const removePerson = (unitId: string, personId: string) =>
  api<Dossier>('DELETE', `/units/${unitId}/people/${personId}`);
export const addAnimal = (
  unitId: string,
  body: { kind: AnimalKind; name?: string | null; passport?: string | null },
) => api<Dossier>('POST', `/units/${unitId}/animals`, body);
export const removeAnimal = (unitId: string, animalId: string) =>
  api<Dossier>('DELETE', `/units/${unitId}/animals/${animalId}`);
export const addAbsence = (
  unitId: string,
  body: { personId: string; fromMonth: string; toMonth: string },
) => api<Dossier>('POST', `/units/${unitId}/absences`, body);
export const removeAbsence = (unitId: string, absenceId: string) =>
  api<Dossier>('DELETE', `/units/${unitId}/absences/${absenceId}`);
export const addCompany = (
  unitId: string,
  body: {
    name: string;
    eik: string;
    email?: string | null;
    representativeEmail?: string | null;
    reason?: string | null;
  },
) => api<Dossier>('POST', `/units/${unitId}/companies`, body);
export const setRepresentative = (unitId: string, personId: string, email: string | null) =>
  api<Dossier>('PUT', `/units/${unitId}/companies/${personId}/representative`, { email });
export const setUsage = (
  unitId: string,
  body: {
    usage: UnitUsage;
    usageMultiplier?: number | null;
    agreements?: string | null;
    reason?: string | null;
  },
) => api<Dossier>('PUT', `/units/${unitId}/usage`, body);

/** "2019-04" → "април 2019" (or "April 2019"). */
export const monthText = (value: string) =>
  new Date(Number(value.slice(0, 4)), Number(value.slice(5, 7)) - 1, 1).toLocaleDateString(locale, {
    month: 'long',
    year: 'numeric',
  });
