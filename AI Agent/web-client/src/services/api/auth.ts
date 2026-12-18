import { API_ENDPOINTS } from '@/config';
import type { AuthResponse } from '@/shared/types';
import { request } from './client';

export async function login(credentials: { email: string; password: string }): Promise<AuthResponse> {
  return request<AuthResponse>({ method: 'POST', url: API_ENDPOINTS.AUTH_LOGIN, data: credentials });
}

export async function register(account: { name: string; email: string; password: string }): Promise<AuthResponse> {
  return request<AuthResponse>({ method: 'POST', url: API_ENDPOINTS.AUTH_REGISTER, data: account });
}

export interface Me {
  id: string;
  email: string;
  name: string;
  messages_today: number;
  daily_message_limit: number;
}

export async function getMe(): Promise<Me> {
  return request<Me>({ method: 'GET', url: API_ENDPOINTS.AUTH_ME });
}

export async function logout(): Promise<void> {
  await request({ method: 'POST', url: API_ENDPOINTS.AUTH_LOGOUT });
}
