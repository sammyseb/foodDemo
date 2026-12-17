import type { Restaurant } from '@/shared/types';
import { cn } from '@/shared/utils';
import { RestaurantCard } from './RestaurantCard';

interface RestaurantListProps {
  restaurants: Restaurant[];
  className?: string;
}

export function RestaurantList({ restaurants, className }: RestaurantListProps) {
  if (restaurants.length === 0) {
    return <div className="py-8 text-center text-gray-500">No restaurants found</div>;
  }

  return (
    <div className={cn('grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3', className)}>
      {restaurants.map((restaurant) => (
        <RestaurantCard key={restaurant.id} restaurant={restaurant} />
      ))}
    </div>
  );
}
