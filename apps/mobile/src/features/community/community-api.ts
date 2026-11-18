import { api } from '../../lib/api-client';

/** Shapes and calls of signals and polls (apps/api/app/community). */

export type IssueStatus = 'NEW' | 'IN_PROGRESS' | 'RESOLVED' | 'WITHDRAWN';
export type WithdrawalStatus = 'PENDING' | 'APPROVED' | 'REJECTED';

export interface Issue {
  id: string;
  title: string;
  description: string;
  status: IssueStatus;
  entrance: string | null;
  floor: number | null;
  authorName: string;
  mine: boolean;
  photoId: string | null;
  lastUpdate: string | null;
  confirmations: number;
  confirmedByMe: boolean;
  withdrawal: WithdrawalStatus | null;
  canConfirm: boolean;
  canWithdraw: boolean;
  canManage: boolean;
  createdAt: string;
  updatedAt: string;
  history: {
    kind: string;
    status: IssueStatus | null;
    text: string | null;
    userName: string;
    createdAt: string;
  }[];
}

export interface Withdrawal {
  id: string;
  issueId: string;
  issueTitle: string;
  requesterName: string;
  reason: string;
  status: WithdrawalStatus;
  confirmations: number;
  createdAt: string;
}

export interface Poll {
  id: string;
  question: string;
  options: { id: string; text: string; votes: number | null }[];
  closesAt: string;
  closed: boolean;
  votedUnits: number;
  totalUnits: number;
  myUnits: number;
  myOptionId: string | null;
  canVote: boolean;
  canManage: boolean;
  createdByName: string;
  createdAt: string;
}

export const communityKey = (buildingId: string) => ['community', buildingId] as const;

export const fetchIssues = (buildingId: string, closed: boolean) =>
  api<Issue[]>('GET', `/buildings/${buildingId}/issues${closed ? '?closed=true' : ''}`);

export const reportIssue = (
  buildingId: string,
  body: {
    title: string;
    description: string;
    entrance: string | null;
    floor: number | null;
    photoId: string | null;
  },
) => api<Issue>('POST', `/buildings/${buildingId}/issues`, body);

export const confirmIssue = (id: string, on: boolean) =>
  api<Issue>(on ? 'PUT' : 'DELETE', `/issues/${id}/confirmation`);

export const setIssueStatus = (id: string, status: 'IN_PROGRESS' | 'RESOLVED', note?: string) =>
  api<Issue>('POST', `/issues/${id}/status`, { status, note: note || null });

export const addIssueNote = (id: string, text: string) =>
  api<Issue>('POST', `/issues/${id}/notes`, { text });

export const requestWithdrawal = (id: string, reason: string) =>
  api<Issue>('POST', `/issues/${id}/withdrawals`, { reason });

export const fetchWithdrawals = (buildingId: string) =>
  api<Withdrawal[]>('GET', `/buildings/${buildingId}/withdrawals`);

export const decideWithdrawal = (id: string, approve: boolean) =>
  api<Withdrawal>('POST', `/withdrawals/${id}/${approve ? 'approve' : 'reject'}`);

export const fetchPolls = (buildingId: string) =>
  api<Poll[]>('GET', `/buildings/${buildingId}/polls`);

export const createPoll = (
  buildingId: string,
  body: { condominiumId?: string; question: string; options: string[]; days: number },
) => api<Poll>('POST', `/buildings/${buildingId}/polls`, body);

export const votePoll = (id: string, optionId: string) =>
  api<Poll>('POST', `/polls/${id}/vote`, { optionId });
export const closePoll = (id: string) => api<Poll>('POST', `/polls/${id}/close`);

/** "Преди един час", "Преди 3 дни", "Вчера" … for the signal cards. */
export function ago(iso: string): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return 'Току-що';
  if (minutes < 60) return minutes === 1 ? 'Преди минута' : `Преди ${minutes} минути`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return hours === 1 ? 'Преди един час' : `Преди ${hours} часа`;
  const days = Math.round(hours / 24);
  return days === 1 ? 'Вчера' : `Преди ${days} дни`;
}

/** "Остават 3 дни" / "Остават 5 часа" until a poll closes. */
export function remaining(iso: string): string {
  const hours = Math.max(0, Math.round((new Date(iso).getTime() - Date.now()) / 3_600_000));
  if (hours < 24) return hours === 1 ? 'Остава 1 час' : `Остават ${hours} часа`;
  const days = Math.round(hours / 24);
  return days === 1 ? 'Остава 1 ден' : `Остават ${days} дни`;
}

export interface CommunitySummary {
  newIssues: number;
  issuesInProgress: number;
  withdrawals: number;
  polls: {
    id: string;
    question: string;
    votedUnits: number;
    totalUnits: number;
    closesAt: string;
  }[];
  protocols: {
    meetingId: string;
    kind: 'GENERAL' | 'EXTRAORDINARY' | 'DISCUSSION';
    startsAt: string;
    draft: boolean;
  }[];
  buildingChatId: string;
  buildingChatMembers: number;
}

export const fetchSummary = (buildingId: string) =>
  api<CommunitySummary>('GET', `/buildings/${buildingId}/community/summary`);

export const postAnnouncement = (buildingId: string, text: string) =>
  api<void>('POST', `/buildings/${buildingId}/announcements`, { text });
