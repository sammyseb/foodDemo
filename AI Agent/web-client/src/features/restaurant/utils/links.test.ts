import { describe, expect, it } from 'vitest';
import type { Restaurant } from '@/shared/types';
import { addressUrl, directionsUrl, mapTile, todaysHours, websiteUrl } from './links';

const place: Restaurant = { id: 'osm:node/1', name: 'Pasta Place', address: '12 Pike St, Seattle', source: 'openstreetmap' };

describe('mapTile', () => {
  it('matches the standard slippy-map tile numbering', () => {
    // Lat 0 / lon 0 is the corner shared by the four middle tiles.
    const centre = mapTile(0, 0, 1);
    expect(centre.url).toBe('https://tile.openstreetmap.org/1/1/1.png');
    expect(centre.leftPercent).toBeCloseTo(0);
    expect(centre.topPercent).toBeCloseTo(0);
    // The map's top-left corner is tile 0,0.
    expect(mapTile(85.05, -179.99, 3).url).toBe('https://tile.openstreetmap.org/3/0/0.png');
  });

  it('finds the tile and the point on it', () => {
    // Pike Place Market, Seattle
    const tile = mapTile(47.6097, -122.3422);
    expect(tile.url).toBe('https://tile.openstreetmap.org/16/10496/22887.png');
    expect(tile.leftPercent).toBeGreaterThanOrEqual(0);
    expect(tile.leftPercent).toBeLessThan(100);
    expect(tile.topPercent).toBeGreaterThanOrEqual(0);
    expect(tile.topPercent).toBeLessThan(100);
  });
});

describe('links', () => {
  it('prefers coordinates for directions', () => {
    expect(directionsUrl({ ...place, lat: 47.6, lon: -122.3 })).toBe(
      'https://www.google.com/maps/dir/?api=1&destination=47.6,-122.3'
    );
    expect(directionsUrl(place)).toContain('destination=Pasta%20Place%2C%2012%20Pike%20St');
    expect(directionsUrl({ id: 'x', name: 'Nowhere', source: 'google' })).toBeUndefined();
  });

  it('links the address to the place map page when there is one', () => {
    expect(addressUrl({ ...place, map_url: 'https://www.openstreetmap.org/node/1' })).toBe(
      'https://www.openstreetmap.org/node/1'
    );
    expect(addressUrl(place)).toContain('google.com/maps/search');
  });

  it('adds a scheme to bare websites', () => {
    expect(websiteUrl('pasta.example')).toBe('https://pasta.example');
    expect(websiteUrl('http://pasta.example')).toBe('http://pasta.example');
    expect(websiteUrl(undefined)).toBeUndefined();
  });

  it("picks today's opening hours", () => {
    const monday = new Date('2026-12-14T12:00:00');
    expect(todaysHours(['Sunday: Closed', 'Monday: 11 AM-10 PM'], monday)).toBe('Monday: 11 AM-10 PM');
    expect(todaysHours(['Mo-Fr 11:00-22:00'], monday)).toBeUndefined();
  });
});
