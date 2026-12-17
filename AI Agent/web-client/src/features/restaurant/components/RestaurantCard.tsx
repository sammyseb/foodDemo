import type { Restaurant } from '@/shared/types';
import { cn } from '@/shared/utils';
import { Clock, ExternalLink, Globe, MapPin, Navigation, Phone, Star, UtensilsCrossed } from 'lucide-react';
import { useState } from 'react';
import { addressUrl, directionsUrl, mapTile, tileUrl, todaysHours, websiteUrl } from '../utils/links';

interface RestaurantCardProps {
  restaurant: Restaurant;
  className?: string;
}

/** The place's photo, else a map around it with a pin, else a placeholder. */
function RestaurantImage({ restaurant }: { restaurant: Restaurant }) {
  const [photoFailed, setPhotoFailed] = useState(false);
  const { name, photo_url: photo, lat, lon } = restaurant;

  if (photo && !photoFailed) {
    return (
      <img
        src={photo}
        alt={name}
        loading="lazy"
        onError={() => setPhotoFailed(true)}
        className="h-full w-full object-cover"
      />
    );
  }

  if (lat !== undefined && lon !== undefined) {
    // A 3x3 block of 256 px tiles, shifted so the restaurant sits in the
    // middle of the frame.
    const tile = mapTile(lat, lon);
    const pointX = 256 + (tile.leftPercent / 100) * 256;
    const pointY = 256 + (tile.topPercent / 100) * 256;
    return (
      <div className="relative h-full w-full overflow-hidden bg-gray-100">
        <div
          className="absolute grid h-[768px] w-[768px] grid-cols-3"
          style={{ left: `calc(50% - ${pointX}px)`, top: `calc(50% - ${pointY}px)` }}
          aria-hidden
        >
          {[-1, 0, 1].flatMap((dy) =>
            [-1, 0, 1].map((dx) => (
              <img
                key={`${dx},${dy}`}
                src={tileUrl(tile.zoom, tile.tileX + dx, tile.tileY + dy)}
                alt=""
                loading="lazy"
                className="h-[256px] w-[256px] max-w-none"
              />
            ))
          )}
        </div>
        <MapPin
          className="absolute left-1/2 top-1/2 h-7 w-7 -translate-x-1/2 -translate-y-full fill-red-500 text-white drop-shadow"
          aria-label={`Map around ${name}`}
        />
        <span className="absolute bottom-0 right-0 bg-white/80 px-1 text-[10px] text-gray-600">
          © OpenStreetMap contributors
        </span>
      </div>
    );
  }

  return (
    <div className="flex h-full w-full items-center justify-center bg-gray-100 text-gray-400">
      <UtensilsCrossed className="h-8 w-8" aria-hidden />
    </div>
  );
}

function Rating({ restaurant }: { restaurant: Restaurant }) {
  const { rating, review_count: reviews, price_level: price } = restaurant;
  if (!rating && !price) return null;
  return (
    <div className="flex items-center gap-2 text-sm">
      {rating ? (
        <span className="flex items-center gap-1" aria-label={`Rated ${rating} out of 5`}>
          <Star className="h-4 w-4 fill-yellow-400 text-yellow-400" aria-hidden />
          <span className="font-medium text-gray-900">{rating.toFixed(1)}</span>
          {reviews ? <span className="text-gray-500">({reviews.toLocaleString()})</span> : null}
        </span>
      ) : null}
      {price ? (
        <span className="text-green-700" aria-label={`Price level ${price} of 4`}>
          {'$'.repeat(price)}
        </span>
      ) : null}
    </div>
  );
}

export function RestaurantCard({ restaurant, className }: RestaurantCardProps) {
  const [showHours, setShowHours] = useState(false);
  const hours = restaurant.opening_hours ?? [];
  const today = todaysHours(hours);
  const address = addressUrl(restaurant);
  const directions = directionsUrl(restaurant);
  const website = websiteUrl(restaurant.website);

  return (
    <article
      className={cn(
        'flex flex-col overflow-hidden rounded-xl border border-gray-200 bg-white shadow-sm transition-shadow hover:shadow-md',
        className
      )}
    >
      <div className="h-36 w-full">
        <RestaurantImage restaurant={restaurant} />
      </div>

      <div className="flex flex-1 flex-col gap-2 p-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="font-semibold leading-snug text-gray-900">
            {restaurant.map_url ? (
              <a href={restaurant.map_url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                {restaurant.name}
              </a>
            ) : (
              restaurant.name
            )}
          </h3>
        </div>

        <Rating restaurant={restaurant} />

        {restaurant.cuisine && restaurant.cuisine.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {restaurant.cuisine.slice(0, 4).map((c) => (
              <span key={c} className="rounded-full bg-gray-100 px-2 py-0.5 text-xs capitalize text-gray-600">
                {c}
              </span>
            ))}
          </div>
        )}

        {restaurant.address && (
          <p className="flex items-start gap-2 text-sm text-gray-600">
            <MapPin className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden />
            {address ? (
              <a href={address} target="_blank" rel="noopener noreferrer" className="hover:text-primary-700 hover:underline">
                {restaurant.address}
              </a>
            ) : (
              restaurant.address
            )}
          </p>
        )}

        {hours.length > 0 && (
          <div className="text-sm text-gray-600">
            <button
              type="button"
              onClick={() => setShowHours((v) => !v)}
              className="flex items-start gap-2 text-left hover:text-gray-900"
              aria-expanded={showHours}
            >
              <Clock className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden />
              <span>{showHours ? 'Hide hours' : today ?? hours[0]}</span>
            </button>
            {showHours && (
              <ul className="ml-6 mt-1 space-y-0.5 text-xs text-gray-500">
                {hours.map((h) => (
                  <li key={h}>{h}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        {restaurant.phone && (
          <a
            href={`tel:${restaurant.phone.replace(/[^\d+]/g, '')}`}
            className="flex items-center gap-2 text-sm text-gray-600 hover:text-primary-700"
          >
            <Phone className="h-4 w-4 flex-shrink-0" aria-hidden />
            {restaurant.phone}
          </a>
        )}

        <div className="mt-auto flex flex-wrap gap-1.5 pt-2">
          {directions && (
            <a
              href={directions}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 rounded-lg bg-primary-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-700"
            >
              <Navigation className="h-3.5 w-3.5" aria-hidden />
              Directions
            </a>
          )}
          {website && (
            <a
              href={website}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 rounded-lg border border-gray-300 px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50"
            >
              <Globe className="h-3.5 w-3.5" aria-hidden />
              Website
            </a>
          )}
          {restaurant.map_url && (
            <a
              href={restaurant.map_url}
              target="_blank"
              rel="noopener noreferrer"
              title={restaurant.source === 'google' ? 'Open in Google Maps' : 'Open in OpenStreetMap'}
              aria-label={restaurant.source === 'google' ? 'Open in Google Maps' : 'Open in OpenStreetMap'}
              className="flex items-center rounded-lg border border-gray-300 px-2 py-1.5 text-gray-700 hover:bg-gray-50"
            >
              <ExternalLink className="h-3.5 w-3.5" aria-hidden />
            </a>
          )}
        </div>
      </div>
    </article>
  );
}
