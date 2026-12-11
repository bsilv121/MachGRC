"use client";

import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { getKeycloak, initKeycloak, login as kcLogin, logout as kcLogout } from "@/lib/auth";
import api from "@/lib/api";

export const AUTH_DISABLED = process.env.NEXT_PUBLIC_AUTH_DISABLED === "true";

export interface UserInfo {
  name: string;
  email: string;
  role: string;
  org_id: string;
  org_name: string | null;
  dev_mode: boolean;
}

interface AuthContextType {
  authenticated: boolean;
  loading: boolean;
  /** Set when the identity provider login worked but no MachGRC account is linked to it. */
  error: string | null;
  userInfo: UserInfo | null;
  devMode: boolean;
  login: () => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType>({
  authenticated: false,
  loading: true,
  error: null,
  userInfo: null,
  devMode: AUTH_DISABLED,
  login: () => {},
  logout: () => {},
});

interface MeResponse {
  keycloak_id: string;
  email: string;
  full_name: string;
  role: string;
  org_id: string | null;
  org_name: string | null;
  dev_mode: boolean;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [authenticated, setAuthenticated] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [userInfo, setUserInfo] = useState<UserInfo | null>(null);
  const started = useRef(false);

  const loadProfile = useCallback(async () => {
    try {
      const me = await api.get<MeResponse>("/auth/me");
      setUserInfo({
        name: me.full_name,
        email: me.email,
        role: me.role,
        org_id: me.org_id ?? "",
        org_name: me.org_name,
        dev_mode: me.dev_mode,
      });
      setError(null);
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load your profile");
      return false;
    }
  }, []);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    if (AUTH_DISABLED) {
      // Local development against a backend running with DEV_AUTH_BYPASS=true
      loadProfile().then((ok) => {
        setAuthenticated(ok);
        setLoading(false);
      });
      return;
    }

    initKeycloak().then(async (auth) => {
      if (!auth) {
        setLoading(false);
        return;
      }
      const kc = getKeycloak();
      api.setToken(kc.token || null);
      api.setTokenProvider(async () => {
        try {
          await kc.updateToken(30);
        } catch {
          return null;
        }
        return kc.token || null;
      });
      api.setUnauthorizedHandler(() => setAuthenticated(false));
      const ok = await loadProfile();
      setAuthenticated(ok);
      setLoading(false);
    });
  }, [loadProfile]);

  return (
    <AuthContext.Provider
      value={{
        authenticated,
        loading,
        error,
        userInfo,
        devMode: AUTH_DISABLED || !!userInfo?.dev_mode,
        login: kcLogin,
        logout: kcLogout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
