import { api } from '../../lib/api-client';

/** Shapes from apps/api/app/library (the documents hub and the offers). */

export type Shelf = 'PROTOCOLS' | 'FINANCE' | 'OFFERS' | 'RULES' | 'TECHNICAL' | 'MINE';
export const SHELVES: Shelf[] = ['PROTOCOLS', 'FINANCE', 'OFFERS', 'RULES', 'TECHNICAL', 'MINE'];
/** The shelves a manager uploads to. Offers have their own form; "Моите документи" fill themselves. */
export type UploadShelf = 'PROTOCOLS' | 'FINANCE' | 'RULES' | 'TECHNICAL';
export const UPLOAD_SHELVES: UploadShelf[] = ['PROTOCOLS', 'FINANCE', 'RULES', 'TECHNICAL'];
export const isUploadShelf = (shelf: Shelf): shelf is UploadShelf =>
  (UPLOAD_SHELVES as Shelf[]).includes(shelf);

export interface LibraryItem {
  id: string;
  shelf: Shelf;
  title: string | null;
  createdAt: string;
  amountCents: number | null;
  meetingKind: 'GENERAL' | 'EXTRAORDINARY' | 'DISCUSSION' | null;
  meetingStartsAt: string | null;
  documentId: string | null;
  meetingId: string | null;
  receiptId: string | null;
  canRemove: boolean;
}

export interface Library {
  shelves: { key: Shelf; count: number }[];
  recent: LibraryItem[];
  managed: { id: string; label: string }[];
}

export interface Offer {
  id: string;
  company: string;
  amountCents: number;
  validUntil: string | null;
  documentId: string | null;
  lowest: boolean;
  chosen: boolean;
  chosenNote: string | null;
  createdAt: string;
}

export interface OfferTopic {
  id: string;
  condominiumId: string;
  title: string;
  note: string | null;
  offers: Offer[];
  canManage: boolean;
  createdAt: string;
}

export const libraryKey = (buildingId: string) => ['library', buildingId] as const;

export const fetchLibrary = (buildingId: string) =>
  api<Library>('GET', `/buildings/${buildingId}/library`);
export const fetchShelf = (buildingId: string, shelf: Shelf) =>
  api<LibraryItem[]>('GET', `/buildings/${buildingId}/library/${shelf}`);
export const addToShelf = (
  condominiumId: string,
  body: { category: UploadShelf; title: string; documentId: string },
) => api<LibraryItem>('POST', `/condominiums/${condominiumId}/library`, body);
export const removeFromShelf = (itemId: string) => api<void>('DELETE', `/library/${itemId}`);

export const fetchOffers = (buildingId: string) =>
  api<OfferTopic[]>('GET', `/buildings/${buildingId}/offers`);
export const createTopic = (condominiumId: string, body: { title: string; note: string | null }) =>
  api<OfferTopic>('POST', `/condominiums/${condominiumId}/offer-topics`, body);
export const addOffer = (
  topicId: string,
  body: {
    company: string;
    amountCents: number;
    validUntil: string | null;
    documentId: string | null;
  },
) => api<OfferTopic>('POST', `/offer-topics/${topicId}/offers`, body);
export const removeOffer = (offerId: string) => api<void>('DELETE', `/offers/${offerId}`);
export const chooseOffer = (offerId: string, note: string | null) =>
  api<OfferTopic>('POST', `/offers/${offerId}/choose`, { note });
