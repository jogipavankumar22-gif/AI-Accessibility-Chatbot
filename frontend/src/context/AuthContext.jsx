import React, { createContext, useContext, useState } from 'react';
import { api } from '../services/api';

const AUTH_STORAGE_KEY = 'visionmate_auth_v1';

const AuthContext = createContext(null);

export function AuthProvider({ children, initialUser = undefined }) {
  const [user, setUser] = useState(() => {
    if (initialUser !== undefined) return initialUser;
    try {
      const saved = localStorage.getItem(AUTH_STORAGE_KEY);
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });

  const saveSession = (data) => {
    const session = {
      token: data.token,
      userId: data.user_id,
      email: data.email,
      name: data.name,
    };
    setUser(session);
    try {
      localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(session));
    } catch {
      // ignore storage quota errors
    }
    return session;
  };

  const login = async (email, password) => {
    const data = await api.login({ email, password });
    return saveSession(data);
  };

  const signup = async (email, password) => {
    return api.signup({ email, password });
  };

  const logout = () => {
    setUser(null);
    try {
      localStorage.removeItem(AUTH_STORAGE_KEY);
    } catch {
      // ignore storage errors
    }
  };

  return (
    <AuthContext.Provider value={{ user, login, signup, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
