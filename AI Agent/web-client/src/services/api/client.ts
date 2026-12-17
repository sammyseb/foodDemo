import { API_ENDPOINTS, API_URL } from '@/config';
import { useAuthStore } from '@/features/auth/stores/authStore';
import axios, { AxiosError, AxiosRequestConfig } from 'axios';

const apiClient = axios.create({
  baseURL: API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor to add auth token
apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('auth_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response interceptor for error handling
apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    // An expired or invalid token signs the user out (the router then shows
    // the login page). A failed login attempt is left to the login form.
    if (error.response?.status === 401 && error.config?.url !== API_ENDPOINTS.AUTH_LOGIN) {
      useAuthStore.getState().logout();
    }
    return Promise.reject(error);
  }
);

export async function request<T>(config: AxiosRequestConfig): Promise<T> {
  const response = await apiClient.request<T>(config);
  return response.data;
}

export { apiClient };
