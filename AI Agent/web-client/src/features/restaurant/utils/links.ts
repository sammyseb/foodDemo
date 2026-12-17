import type { Restaurant } from '@/shared/types';

const TILE_ZOOM = 16;

/**
 * An OpenStreetMap tile around a point, and where the point falls on it (in %).
 * Used as a picture for places without a photo. Tiles must show
 * "© OpenStreetMap contributors" (see openstreetmap.org/copyright).
 */
export function mapTile(lat: number, lon: number, zoom = TILE_ZOOM) {
  const n = 2 ** zoom;
  const x = ((lon + 180) / 360) * n;
  const latRad = (lat * Math.PI) / 180;
  const y = ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * n;
  const tileX = Math.floor(x);
  const tileY = Math.floor(y);
  return {
    zoom,
    tileX,
    tileY,
    url: tileUrl(zoom, tileX, tileY),
    leftPercent: (x - tileX) * 100,
    topPercent: (y - tileY) * 100,
  };
}

export function tileUrl(zoom: number, x: number, y: number): string {
  return `https://tile.openstreetmap.org/${zoom}/${x}/${y}.png`;
}

/** Google Maps directions to the restaurant (no API key needed). */
export function directionsUrl(r: Restaurant): string | undefined {
  if (r.lat !== undefined && r.lon !== undefined) {
    return `https://www.google.com/maps/dir/?api=1&destination=${r.lat},${r.lon}`;
  }
  if (r.address) {
    return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(`${r.name}, ${r.address}`)}`;
  }
  return undefined;
}

/** A link for the address: the place's own map page, else a map search. */
export function addressUrl(r: Restaurant): string | undefined {
  if (r.map_url) return r.map_url;
  if (r.address) return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${r.name}, ${r.address}`)}`;
  return undefined;
}

/** A website link with a scheme, so "example.com" doesn't open as a relative link. */
export function websiteUrl(website?: string): string | undefined {
  if (!website) return undefined;
  return /^https?:\/\//i.test(website) ? website : `https://${website}`;
}

/** "Monday: 11 AM-10 PM" style hours, today's line first when Google gives them per weekday. */
export function todaysHours(hours: string[] = [], now = new Date()): string | undefined {
  const today = now.toLocaleDateString('en-US', { weekday: 'long' });
  return hours.find((h) => h.startsWith(`${today}:`));
}
