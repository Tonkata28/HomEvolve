import { api } from '../../lib/api-client';
import { BuildingCard, JoinRole, Role } from '../buildings/buildings-api';

/** Shapes from GET /buildings/{id}/home and the request endpoints (apps/api/app/buildings). */

export interface ManagedEntrance {
  name: string;
  status: 'ACTIVE' | 'AWAITING_MANAGER' | 'DISPUTED';
  managedByMe: boolean;
  unitCount: number;
  joinCode: string | null;
  condominiumId: string;
}

export interface Management {
  pendingRequests: number;
  unconfirmedOwners: number;
  owners: number;
  entrances: ManagedEntrance[];
  bankAccount: { holder: string; ibanLast4: string; bankName: string } | null;
}

export interface BuildingHome {
  building: BuildingCard;
  managementMode: 'TOGETHER' | 'SEPARATE';
  roles: Role[];
  management: Management | null;
}

export interface IncomingRequest {
  id: string;
  buildingId: string;
  fullName: string;
  email: string;
  buildingName: string;
  entrance: string;
  unit: string;
  role: JoinRole;
  createdAt: string;
  /** Owners of the unit in the house book without an account, to compare with the name above. */
  houseBookOwners: string[];
  matchesHouseBook: boolean;
}

export const homeKey = (buildingId: string) => ['building-home', buildingId] as const;
export const incomingKey = ['join-requests', 'incoming'] as const;

export function fetchHome(buildingId: string): Promise<BuildingHome> {
  return api<BuildingHome>('GET', `/buildings/${buildingId}/home`);
}

export function fetchIncoming(): Promise<IncomingRequest[]> {
  return api<IncomingRequest[]>('GET', '/join-requests/incoming');
}

/** Closes the building for everyone (only a manager of every entrance; the password confirms it). */
export function deleteBuilding(buildingId: string, password: string): Promise<void> {
  return api<void>('DELETE', `/buildings/${buildingId}`, { password });
}

/** The reason is optional; when given it goes into "История на промените". */
export function decideRequest(id: string, approve: boolean, reason?: string): Promise<void> {
  const body = reason?.trim() ? { reason: reason.trim() } : undefined;
  return api<void>('POST', `/join-requests/${id}/${approve ? 'approve' : 'reject'}`, body);
}
