export interface User {
  id: string;
  email: string;
  name: string;
  avatar?: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp: Date | string;
  restaurants?: Restaurant[];
}

/** A saved conversation (listed in the Inbox). Its id is also the server session ID. */
export interface Conversation {
  id: string;
  /** The user it belongs to, so people sharing a browser don't see each other's chats */
  ownerId: string;
  title: string;
  messages: ChatMessage[];
  createdAt: string;
  updatedAt: string;
}

export interface ChatRequest {
  message: string;
  session_id?: string;
}

export interface ChatResponse {
  message: string;
  session_id: string;
  intent?: string;
  entities?: Record<string, unknown>;
  restaurants?: Restaurant[];
}

/** Events streamed by `POST /chat/stream`, in order: session_id, intent, actions, content (or error). */
export type StreamEvent =
  | { type: 'session_id'; session_id: string }
  | { type: 'intent'; data: { intent: string; entities: Record<string, unknown> } }
  | { type: 'actions'; data: { tool: string; output: string }[] }
  | { type: 'restaurants'; data: Restaurant[] }
  | { type: 'content'; text: string }
  | { type: 'error'; error: string };

/** A restaurant as the search tools return it (see MCP/internal/restaurant.go). */
export interface Restaurant {
  id: string;
  name: string;
  address?: string;
  lat?: number;
  lon?: number;
  cuisine?: string[];
  /** One line per day or rule, e.g. "Monday: 11 AM-10 PM" or "Mo-Fr 11:00-22:00" */
  opening_hours?: string[];
  website?: string;
  phone?: string;
  /** The place on Google Maps or OpenStreetMap */
  map_url?: string;
  /** Google only */
  rating?: number;
  review_count?: number;
  /** 1 ($) to 4 ($$$$); Google only */
  price_level?: number;
  /** Google only */
  photo_url?: string;
  source: 'openstreetmap' | 'google';
}

export interface HealthResponse {
  status: 'healthy' | 'unhealthy';
  service: string;
}
