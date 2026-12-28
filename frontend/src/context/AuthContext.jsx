import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import {
  api,
  cancelPendingUserRequests,
  setAuthToken,
  setUnauthorizedHandler,
} from '../services/api';
import { globalSpeechManager } from '../services/globalSpeechManager';

const AUTH_STORAGE_KEY = 'visionmate_auth_v1';

const AuthContext = createContext(null);

function loadStoredSession() {
  try {
    const saved = localStorage.getItem(AUTH_STORAGE_KEY);
    if (!saved) return null;
    const parsed = JSON.parse(saved);
    if (parsed?.token) {
      setAuthToken(parsed.token);
    }
    return parsed;
  } catch {
    return null;
  }
}

export function AuthProvider({ children, initialUser = undefined }) {
  const [user, setUser] = useState(() => {
    if (initialUser !== undefined) {
      setAuthToken(initialUser?.token || '');
      return initialUser;
    }
    return loadStoredSession();
  });

  const cleanupHandlersRef = useRef(new Set());

  const registerCleanupHandler = useCallback((fn) => {
    if (typeof fn !== 'function') return () => {};
    cleanupHandlersRef.current.add(fn);
    return () => cleanupHandlersRef.current.delete(fn);
  }, []);

  const clearLocalSession = useCallback(() => {
    cancelPendingUserRequests();
    try {
      globalSpeechManager.stop();
    } catch {
      // ignore speech stop errors
    }
    for (const fn of cleanupHandlersRef.current) {
      try {
        fn();
      } catch {
        // ignore cleanup errors
      }
    }
    setAuthToken('');
    setUser(null);
    try {
      localStorage.removeItem(AUTH_STORAGE_KEY);
    } catch {
      // ignore storage errors
    }
  }, []);

  const saveSession = useCallback((data) => {
    cancelPendingUserRequests();
    const authProviders = Array.isArray(data.auth_providers) ? data.auth_providers : [];
    const session = {
      token: data.token,
      userId: data.user_id,
      email: data.email,
      name: data.name,
      sessionId: data.session_id || '',
      activitySessionId: data.activity_session_id || '',
      expiresAt: data.expires_at || '',
      authProviders,
      hasPassword: data.has_password !== undefined ? Boolean(data.has_password) : true,
    };
    setAuthToken(session.token);
    setUser(session);
    try {
      localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(session));
    } catch {
      // ignore storage quota errors
    }
    return session;
  }, []);

  const login = async (email, password) => {
    const data = await api.login({ email, password });
    return saveSession(data);
  };
  const googleLogin = async (credential) => {
    const data = await api.googleAuth(credential);
    return saveSession(data);
  };

  const linkGoogle = useCallback(async (credential) => {
    const data = await api.linkGoogle(credential);
    setUser((prev) => {
      if (!prev) return prev;
      const next = {
        ...prev,
        authProviders: Array.isArray(data.auth_providers)
          ? data.auth_providers
          : prev.authProviders || [],
        hasPassword:
          data.has_password !== undefined ? Boolean(data.has_password) : prev.hasPassword,
      };
      try {
        localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // ignore storage quota errors
      }
      return next;
    });
    return data;
  }, []);

  const signup = async (email, password) => {
    return api.signup({ email, password });
  };

  const logout = useCallback(() => {
    // Capture token/session before clearing so backend revocation can fire
    api.logout().catch(() => {});
    clearLocalSession();
  }, [clearLocalSession]);

  // Register global 401 handler so expired/revoked sessions log out cleanly
  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearLocalSession();
    });
    return () => setUnauthorizedHandler(null);
  }, [clearLocalSession]);

  // Validate persisted session with backend on initial mount
  useEffect(() => {
    if (initialUser !== undefined || !user?.token) return;
    let active = true;
    api
      .getMe()
      .then((me) => {
        if (!active || !me?.user_id) return;
        setUser((prev) =>
          prev
            ? {
                ...prev,
                userId: me.user_id,
                email: me.email,
                name: me.name,
                sessionId: me.session_id || prev.sessionId,
                activitySessionId: me.activity_session_id || prev.activitySessionId,
                expiresAt: me.expires_at || prev.expiresAt,
                authProviders: Array.isArray(me.auth_providers)
                  ? me.auth_providers
                  : prev.authProviders || [],
                hasPassword:
                  me.has_password !== undefined ? Boolean(me.has_password) : prev.hasPassword,
              }
            : prev
        );
      })
      .catch(() => {
        // 401 already triggers clearLocalSession via unauthorizedHandler; ignore offline network errors
      });
    return () => {
      active = false;
    };
  }, [initialUser]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <AuthContext.Provider
      value={{ user, login, signup, logout, googleLogin, linkGoogle, registerCleanupHandler }}
    >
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
