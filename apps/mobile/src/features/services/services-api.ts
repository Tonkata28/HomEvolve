import { api } from '../../lib/api-client';

/** Shapes from apps/api/app/providers („Услуги“). */

export const CATEGORIES = [
  'PLUMBING',
  'ELECTRICAL',
  'MAINTENANCE',
  'LIFTS',
  'WELDING',
  'ROOFING',
  'FACADES',
  'PAINTING',
  'CONSTRUCTION',
  'WINDOWS',
  'LOCKSMITH',
  'SECURITY',
  'HEATING',
  'CHIMNEYS',
  'FIRE_SAFETY',
  'CLEANING',
  'CARPETS',
  'PEST_CONTROL',
  'GARDENING',
  'WASTE',
  'MOVING',
  'TELECOM',
  'ENERGY',
  'PROPERTY_MANAGER',
  'ACCOUNTING',
  'LEGAL',
  'REAL_ESTATE',
  'CREDIT',
  'INSURANCE',
  'VALUATION',
  'DESIGN',
  'SURVEYING',
] as const;
export type Category = (typeof CATEGORIES)[number];
export const isCategory = (value: string): value is Category =>
  (CATEGORIES as readonly string[]).includes(value);

export interface Places {
  regions: { code: string; name: string }[];
  towns: { name: string; region: string }[];
}

export interface ServicesHome {
  city: string;
  region: string | null;
  regionName: string | null;
  canSetRegion: boolean;
  counts: Partial<Record<Category, number>>;
}

export interface Review {
  authorName: string;
  rating: number;
  comment: string;
  createdAt: string;
  mine: boolean;
}

export interface Provider {
  id: string;
  category: Category;
  name: string;
  phone: string;
  description: string;
  rating: number | null;
  ratingCount: number;
  reviews: Review[];
  fromMyBuilding: boolean;
  canRemove: boolean;
  createdAt: string;
}

export interface GooglePlace {
  id: string;
  name: string;
  address: string | null;
  phone: string | null;
  rating: number | null;
  ratingCount: number;
  mapsUrl: string | null;
  website: string | null;
}

export interface GoogleResult {
  status: 'OK' | 'SAMPLE' | 'OFF' | 'ERROR' | 'LIMIT' | 'NO_TOWN';
  places: GooglePlace[];
}

export interface PlaceDetails {
  status: 'OK' | 'SAMPLE' | 'OFF' | 'ERROR' | 'LIMIT';
  id: string;
  name: string;
  kind: string | null;
  summary: string | null;
  address: string | null;
  phone: string | null;
  website: string | null;
  mapsUrl: string | null;
  rating: number | null;
  ratingCount: number;
  openNow: boolean | null;
  hours: string[];
  reviews: {
    authorName: string;
    authorUrl: string | null;
    rating: number;
    text: string;
    when: string | null;
  }[];
}

export const servicesKey = (buildingId: string) => ['services', buildingId] as const;
export const placesKey = ['places'] as const;

export const fetchPlaces = () => api<Places>('GET', '/places');
export const fetchServicesHome = (buildingId: string) =>
  api<ServicesHome>('GET', `/buildings/${buildingId}/services`);
export const setRegion = (buildingId: string, region: string) =>
  api<ServicesHome>('PUT', `/buildings/${buildingId}/region`, { region });
export const fetchProviders = (buildingId: string, category: Category) =>
  api<Provider[]>('GET', `/buildings/${buildingId}/services/${category}`);
export const fetchGoogle = (buildingId: string, category: Category) =>
  api<GoogleResult>('GET', `/buildings/${buildingId}/services/${category}/google`);
export const fetchPlaceDetails = (buildingId: string, placeId: string) =>
  api<PlaceDetails>('GET', `/buildings/${buildingId}/google-places/${encodeURIComponent(placeId)}`);
export const recommend = (
  buildingId: string,
  category: Category,
  body: { name: string; phone: string; note: string; rating: number; comment: string },
) => api<Provider>('POST', `/buildings/${buildingId}/services/${category}/recommendations`, body);
export const reviewProvider = (
  buildingId: string,
  providerId: string,
  body: { rating: number; comment: string },
) =>
  api<Provider>('POST', `/buildings/${buildingId}/service-providers/${providerId}/reviews`, body);
export const removeProvider = (providerId: string) =>
  api<void>('DELETE', `/service-providers/${providerId}`);
