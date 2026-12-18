export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';
export const APP_NAME = import.meta.env.VITE_APP_NAME || 'Restaurant Agent';
export const APP_VERSION = import.meta.env.VITE_APP_VERSION || '1.0.0';

export const API_ENDPOINTS = {
  AUTH_LOGIN: '/auth/login',
  AUTH_LOGOUT: '/auth/logout',
  AUTH_REGISTER: '/auth/register',
  AUTH_ME: '/auth/me',
  CONVERSATIONS: '/conversations',
  CHAT: '/chat',
  CHAT_STREAM: '/chat/stream',
  SEARCH: '/search',
  HEALTH: '/health',
} as const;

export const CHAT_SUGGESTIONS = [
  'Find Italian restaurants in Seattle',
  'Where can I get sushi in Capitol Hill, Seattle?',
  'Cheap Thai food in Boston',
  'Vegan restaurants in Portland',
] as const;

/** Cuisines offered as quick filters on Home and Explore. */
export const CUISINES = [
  { id: 'italian', label: 'Italian', emoji: '🍝' },
  { id: 'japanese', label: 'Japanese', emoji: '🍣' },
  { id: 'mexican', label: 'Mexican', emoji: '🌮' },
  { id: 'thai', label: 'Thai', emoji: '🍜' },
  { id: 'indian', label: 'Indian', emoji: '🍛' },
  { id: 'chinese', label: 'Chinese', emoji: '🥟' },
  { id: 'pizza', label: 'Pizza', emoji: '🍕' },
  { id: 'vegan', label: 'Vegan', emoji: '🥗' },
] as const;

export const PLACE_TYPES = [
  { id: 'restaurant', label: 'Restaurants' },
  { id: 'cafe', label: 'Cafés' },
  { id: 'fast_food', label: 'Fast food' },
  { id: 'bar', label: 'Bars' },
] as const;
