'use client';

import { createContext, useContext, useState, useEffect, useCallback, ReactNode } from 'react';
import { authAPI, onTokenRefresh } from './api';

interface User {
  id: string;
  email: string;
  full_name: string;
  role: 'admin' | 'user';
  is_active: boolean;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (email: string, password: string, fullName: string) => Promise<User>;
  logout: () => void;
  isAdmin: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const loadUser = useCallback(async (accessToken: string) => {
    try {
      const userData = await authAPI.me(accessToken);
      setUser(userData);
      setToken(accessToken);
    } catch {
      // Access token expired — try refreshing
      const refreshToken = localStorage.getItem('refresh_token');
      if (refreshToken) {
        try {
          const result = await authAPI.refresh(refreshToken);
          localStorage.setItem('access_token', result.access_token);
          localStorage.setItem('refresh_token', result.refresh_token);
          const userData = await authAPI.me(result.access_token);
          setUser(userData);
          setToken(result.access_token);
          return;
        } catch {
          // Refresh also failed — full logout
        }
      }
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      setUser(null);
      setToken(null);
    }
  }, []);

  useEffect(() => {
    const savedToken = localStorage.getItem('access_token');
    if (savedToken) {
      loadUser(savedToken).finally(() => setIsLoading(false));
    } else {
      setIsLoading(false);
    }
  }, [loadUser]);

  // Keep context in sync when fetchAPI silently refreshes the token.
  useEffect(() => {
    onTokenRefresh((newToken) => setToken(newToken));
    return () => onTokenRefresh(null);
  }, []);

  const login = async (email: string, password: string): Promise<User> => {
    const result = await authAPI.login(email, password);
    localStorage.setItem('access_token', result.access_token);
    localStorage.setItem('refresh_token', result.refresh_token);
    const userData = await authAPI.me(result.access_token);
    setUser(userData);
    setToken(result.access_token);
    return userData;
  };

  const register = async (email: string, password: string, fullName: string): Promise<User> => {
    await authAPI.register(email, password, fullName);
    return await login(email, password);
  };

  const logout = () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    setUser(null);
    setToken(null);
  };

  return (
    <AuthContext.Provider value={{ user, token, isLoading, login, register, logout, isAdmin: user?.role === 'admin' }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within AuthProvider');
  return context;
}
