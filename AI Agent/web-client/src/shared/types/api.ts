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
  timestamp: Date;
  restaurants?: Restaurant[];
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
}

/** Events streamed by `POST /chat/stream`, in order: session_id, intent, actions, content (or error). */
export type StreamEvent =
  | { type: 'session_id'; session_id: string }
  | { type: 'intent'; data: { intent: string; entities: Record<string, unknown> } }
  | { type: 'actions'; data: { tool: string; output: string }[] }
  | { type: 'content'; text: string }
  | { type: 'error'; error: string };

export interface Restaurant {
  id: string;
  name: string;
  address: string;
  rating?: number;
  review_count?: number;
  price_level?: number;
  cuisine_type?: string[];
  photo_url?: string;
  phone_number?: string;
  website?: string;
  opening_hours?: OpeningHours[];
  location?: {
    lat: number;
    lng: number;
  };
}

export interface OpeningHours {
  day: number;
  open: string;
  close: string;
  closed?: boolean;
}

export interface HealthResponse {
  status: 'healthy' | 'unhealthy';
  service: string;
}
