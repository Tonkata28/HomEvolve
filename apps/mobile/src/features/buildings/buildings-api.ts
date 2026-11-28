import { api } from '../../lib/api-client';

/** Shapes returned by the API (apps/api/app/buildings/schemas.py). */

export interface BuildingCard {
  id: string;
  name: string;
  address: string;
  city: string;
  photoUrl: string | null;
}

export type RoleKind = 'MANAGER' | 'OWNER' | 'TENANT' | 'RESIDENT';

export interface Role {
  kind: RoleKind;
  /** null for a manager of the whole building. */
  entrance: string | null;
  unit: string | null;
}

export interface MyBuilding extends BuildingCard {
  roles: Role[];
}

export type JoinRole = 'OWNER' | 'TENANT';

export interface MyRequest {
  id: string;
  building: BuildingCard;
  entrance: string;
  unit: string;
  role: JoinRole;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'CANCELLED';
  createdAt: string;
}

export interface Overview {
  buildings: MyBuilding[];
  requests: MyRequest[];
}

export interface LookupResult {
  building: BuildingCard;
  entrances: { id: string; name: string; units: { id: string; number: string; floor: number }[] }[];
}

export const overviewKey = ['my-buildings'] as const;

export function fetchOverview(): Promise<Overview> {
  return api<Overview>('GET', '/my-buildings');
}

export function lookupCode(code: string): Promise<LookupResult> {
  return api<LookupResult>('POST', '/join/lookup', { code });
}

export function sendJoinRequest(
  code: string,
  role: JoinRole,
  unitIds: string[],
): Promise<MyRequest[]> {
  return api<MyRequest[]>('POST', '/join-requests', { code, role, unitIds });
}

export function cancelJoinRequest(id: string): Promise<void> {
  return api<void>('DELETE', `/join-requests/${id}`);
}
