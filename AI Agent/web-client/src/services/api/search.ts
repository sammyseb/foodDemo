import { API_ENDPOINTS } from '@/config';
import type { Restaurant } from '@/shared/types';
import { request } from './client';

export interface SearchParams {
  location: string;
  cuisine?: string;
  place_type?: string;
  radius?: number;
  limit?: number;
}

export interface SearchResult {
  restaurants: Restaurant[];
  source: 'openstreetmap' | 'google' | null;
}

/** Find restaurants near a place (no AI; for browsing). */
export async function searchRestaurants(params: SearchParams): Promise<SearchResult> {
  return request<SearchResult>({ method: 'POST', url: API_ENDPOINTS.SEARCH, data: params });
}
