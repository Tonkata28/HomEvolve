import { api, apiFile } from '../../lib/api-client';

/** Shapes and calls of meetings and the protocol assistant (apps/api/app/meetings). */

export type MeetingKind = 'GENERAL' | 'EXTRAORDINARY' | 'DISCUSSION';
export type MeetingFormat = 'IN_PERSON' | 'ONLINE' | 'HYBRID';
export type Result = 'ACCEPTED' | 'REJECTED' | 'POSTPONED' | 'NO_DECISION';

export interface ProtocolInfo {
  status: 'DRAFT' | 'PUBLISHED';
  version: number;
  authorName: string;
  updatedAt: string;
  publishedAt: string | null;
}

export interface Meeting {
  id: string;
  condominiumId: string;
  kind: MeetingKind;
  startsAt: string;
  place: string;
  format: MeetingFormat;
  onlineUrl: string | null;
  internalVideo: boolean;
  roomEndedAt: string | null;
  chair: string | null;
  secretary: string | null;
  agenda: { id: string; title: string }[];
  cancelled: boolean;
  past: boolean;
  upcoming: boolean;
  myIntention: boolean | null;
  going: number;
  notGoing: number;
  protocol: ProtocolInfo | null;
  decisions: { title: string; result: Result; text: string | null; followUp: string | null }[];
  canManage: boolean;
  canIntend: boolean;
}

export interface ProtocolItem {
  agendaItemId: string;
  discussed: boolean;
  summary: string | null;
  proposal: string | null;
  voted: boolean;
  votesFor: number | null;
  votesAgainst: number | null;
  votesAbstain: number | null;
  result: Result;
  followUp: string | null;
  majority?: Majority;
  unitVotes?: Record<string, Vote>;
}

export type { AttendanceMode, Majority, Round, Vote } from './quorum';
export { MAJORITIES, quorumOf, tallyOf } from './quorum';
import type { AttendanceMode, Majority, Round, Vote } from './quorum';

export interface ProtocolAnswers {
  chair: string;
  secretary: string;
  present: number;
  representedUnits: number;
  proxies: boolean;
  proxiesCount: number;
  proxiesNote: string | null;
  notes: string | null;
  items: ProtocolItem[];
  attendance?: { unitId: string; mode: AttendanceMode }[];
  round?: Round;
}

export interface ProtocolData {
  meeting: Meeting;
  info: ProtocolInfo | null;
  answers: ProtocolAnswers | null;
  totalUnits: number;
  units: { id: string; number: string; entrance: string; idealParts: number | null }[];
  dominantOwner: boolean;
}

export const meetingsKey = (buildingId: string) => ['community', buildingId, 'meetings'] as const;

export const fetchMeetings = (buildingId: string) =>
  api<Meeting[]>('GET', `/buildings/${buildingId}/meetings`);

export const planMeeting = (
  buildingId: string,
  body: {
    condominiumId?: string;
    kind: MeetingKind;
    startsAt: string;
    place: string;
    format: MeetingFormat;
    onlineUrl: string | null;
    internalVideo?: boolean;
    chair: string | null;
    secretary: string | null;
    agenda: string[];
  },
) => api<Meeting>('POST', `/buildings/${buildingId}/meetings`, body);

export const setIntention = (id: string, going: boolean) =>
  api<Meeting>('PUT', `/meetings/${id}/intention`, { going });

export const cancelMeeting = (id: string) => api<Meeting>('POST', `/meetings/${id}/cancel`);

export const fetchProtocol = (id: string) => api<ProtocolData>('GET', `/meetings/${id}/protocol`);

export const saveProtocol = (id: string, answers: ProtocolAnswers) =>
  api<ProtocolData>('PUT', `/meetings/${id}/protocol`, answers);

export interface AiSuggestion {
  field: 'summary' | 'proposal' | 'followUp' | 'notes';
  agendaItemId: string | null;
  original: string;
  suggestion: string;
}

/** Reworded texts for the form as it is now; nothing is saved (MEET06). */
export const fetchAiSuggestions = (id: string, answers: ProtocolAnswers) =>
  api<{ suggestions: AiSuggestion[]; dropped: number }>(
    'POST',
    `/meetings/${id}/protocol/ai-suggestions`,
    answers,
  );

export const publishProtocol = (id: string) =>
  api<ProtocolData>('POST', `/meetings/${id}/protocol/publish`);

/** Opens a generated PDF (protocol or invitation) in the viewer; checked on the server first (MEET09). */
export async function openPdf(path: string): Promise<void> {
  const file = await apiFile(path);
  window.open(URL.createObjectURL(new Blob([file], { type: 'application/pdf' })), '_blank');
}

/** Saves the editable Word protocol (MEET05). */
export async function downloadDocx(meetingId: string, name: string): Promise<void> {
  const file = await apiFile(`/meetings/${meetingId}/protocol.docx`);
  const link = document.createElement('a');
  link.href = URL.createObjectURL(file);
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}

export interface MeetingRoom {
  meetingId: string;
  buildingId: string;
  startsAt: string;
  opensAt: string;
  serverNow: string;
  startedAt: string | null;
  endedAt: string | null;
  state: 'SCHEDULED' | 'WAITING' | 'LIVE' | 'ENDED' | 'CANCELLED';
  configured: boolean;
  canHost: boolean;
  canJoin: boolean;
  agenda: string[];
}
export const roomKey = (id: string) => ['meeting-room', id] as const;
export const fetchMeetingRoom = (id: string) => api<MeetingRoom>('GET', `/meetings/${id}/room`);
export const joinMeetingRoom = (id: string) =>
  api<{ url: string; token: string }>('POST', `/meetings/${id}/room/join`);
export const startMeetingRoom = (id: string) =>
  api<MeetingRoom>('POST', `/meetings/${id}/room/start`);
export const endMeetingRoom = (id: string) => api<MeetingRoom>('POST', `/meetings/${id}/room/end`);
