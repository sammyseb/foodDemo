import { CUISINES, PLACE_TYPES } from '@/config';
import { RestaurantList } from '@/features/restaurant/components';
import { searchRestaurants, type SearchResult } from '@/services/api/search';
import { Button, Input, Spinner } from '@/shared/components';
import { cn } from '@/shared/utils';
import { isAxiosError } from 'axios';
import { MapPin } from 'lucide-react';
import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

const LAST_LOCATION_KEY = 'explore-location';

function errorMessage(err: unknown): string {
  if (isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (err.response?.status === 422 && typeof detail === 'string') {
      return detail.replace(/^Search failed: /, '').replace(/^could not/, 'Could not');
    }
    if (err.response?.status === 429) return 'Too many searches. Please wait a moment.';
  }
  return 'The search is unavailable right now. Please try again.';
}

export function ExplorePage() {
  // The search lives in the URL, so it survives reloads and can be shared.
  const [params, setParams] = useSearchParams();
  const location = params.get('location') ?? localStorage.getItem(LAST_LOCATION_KEY) ?? '';
  const cuisine = params.get('cuisine') ?? '';
  const placeType = params.get('type') ?? 'restaurant';

  const [locationInput, setLocationInput] = useState(location);
  const [result, setResult] = useState<SearchResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!location) return;
    let cancelled = false;
    setLoading(true);
    setError('');
    searchRestaurants({ location, cuisine, place_type: placeType, limit: 18 })
      .then((r) => !cancelled && setResult(r))
      .catch((err) => !cancelled && (setResult(null), setError(errorMessage(err))))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [location, cuisine, placeType]);

  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    if (!next.get('location') && location) next.set('location', location);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next);
  };

  const submitLocation = (e: React.FormEvent) => {
    e.preventDefault();
    const value = locationInput.trim();
    if (!value) return;
    localStorage.setItem(LAST_LOCATION_KEY, value);
    update({ location: value });
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <h1 className="text-2xl font-bold text-gray-900">Explore</h1>
      <p className="mt-1 text-gray-600">Browse restaurants by place, cuisine and type.</p>

      <form onSubmit={submitLocation} className="mt-6 flex gap-2">
        <div className="flex-1">
          <Input
            placeholder="City or neighborhood, e.g. Capitol Hill, Seattle"
            value={locationInput}
            onChange={(e) => setLocationInput(e.target.value)}
            leftIcon={<MapPin className="h-5 w-5" />}
            aria-label="Location"
          />
        </div>
        <Button type="submit" disabled={!locationInput.trim()}>
          Search
        </Button>
      </form>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => update({ cuisine: '' })}
          className={cn(
            'rounded-full border px-3 py-1.5 text-sm',
            !cuisine ? 'border-primary-600 bg-primary-600 text-white' : 'border-gray-300 bg-white text-gray-700 hover:border-gray-400'
          )}
        >
          All cuisines
        </button>
        {CUISINES.map((c) => (
          <button
            key={c.id}
            type="button"
            aria-pressed={cuisine === c.id}
            onClick={() => update({ cuisine: cuisine === c.id ? '' : c.id })}
            className={cn(
              'rounded-full border px-3 py-1.5 text-sm',
              cuisine === c.id
                ? 'border-primary-600 bg-primary-600 text-white'
                : 'border-gray-300 bg-white text-gray-700 hover:border-gray-400'
            )}
          >
            <span aria-hidden>{c.emoji}</span> {c.label}
          </button>
        ))}
        <select
          value={placeType}
          onChange={(e) => update({ type: e.target.value === 'restaurant' ? '' : e.target.value })}
          aria-label="Type of place"
          className="ml-auto rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700"
        >
          {PLACE_TYPES.map((t) => (
            <option key={t.id} value={t.id}>
              {t.label}
            </option>
          ))}
        </select>
      </div>

      <div className="mt-8">
        {!location ? (
          <p className="py-12 text-center text-gray-500">Enter a city or neighborhood to start exploring.</p>
        ) : loading ? (
          <div className="flex items-center justify-center gap-2 py-12 text-gray-500">
            <Spinner size="sm" /> Searching {location}...
          </div>
        ) : error ? (
          <p className="py-12 text-center text-red-600">{error}</p>
        ) : result ? (
          <>
            <p className="mb-4 text-sm text-gray-600">
              {result.restaurants.length} place{result.restaurants.length === 1 ? '' : 's'} in {location}
              {result.source === 'openstreetmap' && (
                <span className="text-gray-400"> · Data © OpenStreetMap contributors</span>
              )}
            </p>
            <RestaurantList restaurants={result.restaurants} />
          </>
        ) : null}
      </div>
    </div>
  );
}
