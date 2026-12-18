import { APP_NAME } from '@/config';
import { useAuthStore } from '@/features/auth/stores/authStore';
import { login, register } from '@/services/api/auth';
import { Button, Card, Input } from '@/shared/components';
import { cn } from '@/shared/utils';
import { isAxiosError } from 'axios';
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';

type Mode = 'signin' | 'signup';

const MIN_PASSWORD_LENGTH = 8;

function errorMessage(err: unknown, mode: Mode): string {
  const status = isAxiosError(err) ? err.response?.status : undefined;
  if (status === 401) return 'Incorrect email or password.';
  if (status === 409) return 'An account with this email already exists. Sign in instead.';
  if (status === 422) return 'Please check your details: enter a valid email address.';
  if (status === 429) return 'Too many attempts. Please wait a minute and try again.';
  return mode === 'signup' ? 'Could not create your account. Please try again.' : 'Could not reach the server. Please try again.';
}

export function LoginPage() {
  const navigate = useNavigate();
  const { login: storeLogin, setLoading, isLoading } = useAuthStore();
  const [mode, setMode] = useState<Mode>('signin');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');

  const switchMode = (next: Mode) => {
    setMode(next);
    setError('');
    setPassword('');
    setConfirm('');
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (mode === 'signup') {
      if (password.length < MIN_PASSWORD_LENGTH) {
        setError(`Use at least ${MIN_PASSWORD_LENGTH} characters for your password.`);
        return;
      }
      if (password !== confirm) {
        setError("The passwords don't match.");
        return;
      }
    }

    setLoading(true);
    try {
      const response =
        mode === 'signup'
          ? await register({ name: name.trim(), email: email.trim(), password })
          : await login({ email: email.trim(), password });
      storeLogin(response.user, response.access_token);
      navigate('/');
    } catch (err) {
      setError(errorMessage(err, mode));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50 p-4">
      <Card className="w-full max-w-md">
        <div className="mb-6 text-center">
          <h1 className="text-2xl font-bold text-gray-900">{APP_NAME}</h1>
          <p className="mt-2 text-gray-500">
            {mode === 'signin' ? 'Sign in to continue' : 'Create an account to get started'}
          </p>
        </div>

        <div className="mb-6 grid grid-cols-2 rounded-lg bg-gray-100 p-1" role="tablist">
          {(['signin', 'signup'] as const).map((m) => (
            <button
              key={m}
              type="button"
              role="tab"
              aria-selected={mode === m}
              onClick={() => switchMode(m)}
              className={cn(
                'rounded-md py-2 text-sm font-medium',
                mode === m ? 'bg-white text-gray-900 shadow-sm' : 'text-gray-500 hover:text-gray-700'
              )}
            >
              {m === 'signin' ? 'Sign in' : 'Create account'}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === 'signup' && (
            <Input
              label="Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Your name"
              autoComplete="name"
              maxLength={60}
              required
            />
          )}

          <Input
            label="Email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            autoComplete="email"
            required
          />

          <Input
            label="Password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
            helperText={mode === 'signup' ? `At least ${MIN_PASSWORD_LENGTH} characters` : undefined}
            required
          />

          {mode === 'signup' && (
            <Input
              label="Confirm password"
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              placeholder="••••••••"
              autoComplete="new-password"
              required
            />
          )}

          {error && (
            <p className="text-sm text-red-600" role="alert">
              {error}
            </p>
          )}

          <Button type="submit" className="w-full" isLoading={isLoading}>
            {mode === 'signin' ? 'Sign In' : 'Create Account'}
          </Button>
        </form>
      </Card>
    </div>
  );
}
