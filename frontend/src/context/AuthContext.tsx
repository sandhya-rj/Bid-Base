"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { apiAuth, getStoredToken } from "@/lib/api";
import type { Role, UserMeResponse, WorkspaceMembership } from "@/lib/types";

interface AuthContextValue {
  token: string | null;
  user: UserMeResponse | null;
  activeWorkspaceId: string | null;
  activeWorkspace: WorkspaceMembership | null;
  activeRole: Role | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    workspace_name: string;
  }) => Promise<void>;
  logout: () => void;
  switchWorkspace: (workspaceId: string) => void;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserMeResponse | null>(null);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(
    null
  );
  const [loading, setLoading] = useState(true);

  const loadMe = useCallback(async (tok: string, preferredWsId?: string) => {
    const me = await apiAuth.me(tok);
    setUser(me);
    const savedWs =
      preferredWsId ||
      (typeof window !== "undefined"
        ? window.localStorage.getItem("bidbase_workspace_id")
        : null);
    const match =
      me.workspaces.find((w) => w.workspace_id === savedWs) ||
      me.workspaces[0] ||
      null;
    if (match) {
      setActiveWorkspaceId(match.workspace_id);
      if (typeof window !== "undefined") {
        window.localStorage.setItem("bidbase_workspace_id", match.workspace_id);
      }
    }
  }, []);

  useEffect(() => {
    const tok = getStoredToken();
    if (!tok) {
      setLoading(false);
      return;
    }
    setToken(tok);
    loadMe(tok)
      .catch(() => {
        if (typeof window !== "undefined") {
          window.localStorage.removeItem("bidbase_token");
          window.localStorage.removeItem("bidbase_workspace_id");
        }
        setToken(null);
        setUser(null);
        setActiveWorkspaceId(null);
      })
      .finally(() => setLoading(false));
  }, [loadMe]);

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await apiAuth.login({ email, password });
      if (typeof window !== "undefined") {
        window.localStorage.setItem("bidbase_token", res.access_token);
        window.localStorage.setItem("bidbase_workspace_id", res.workspace_id);
      }
      setToken(res.access_token);
      await loadMe(res.access_token, res.workspace_id);
    },
    [loadMe]
  );

  const register = useCallback(
    async (payload: {
      email: string;
      password: string;
      full_name: string;
      workspace_name: string;
    }) => {
      const res = await apiAuth.register(payload);
      if (typeof window !== "undefined") {
        window.localStorage.setItem("bidbase_token", res.access_token);
        window.localStorage.setItem("bidbase_workspace_id", res.workspace_id);
      }
      setToken(res.access_token);
      await loadMe(res.access_token, res.workspace_id);
    },
    [loadMe]
  );

  const logout = useCallback(() => {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("bidbase_token");
      window.localStorage.removeItem("bidbase_workspace_id");
    }
    setToken(null);
    setUser(null);
    setActiveWorkspaceId(null);
  }, []);

  const switchWorkspace = useCallback((workspaceId: string) => {
    setActiveWorkspaceId(workspaceId);
    if (typeof window !== "undefined") {
      window.localStorage.setItem("bidbase_workspace_id", workspaceId);
    }
  }, []);

  const refreshMe = useCallback(async () => {
    if (token) {
      await loadMe(token, activeWorkspaceId || undefined);
    }
  }, [token, activeWorkspaceId, loadMe]);

  const activeWorkspace = useMemo(() => {
    if (!user || !activeWorkspaceId) return null;
    return (
      user.workspaces.find((w) => w.workspace_id === activeWorkspaceId) || null
    );
  }, [user, activeWorkspaceId]);

  const value = useMemo<AuthContextValue>(
    () => ({
      token,
      user,
      activeWorkspaceId,
      activeWorkspace,
      activeRole: activeWorkspace?.role || null,
      loading,
      login,
      register,
      logout,
      switchWorkspace,
      refreshMe,
    }),
    [
      token,
      user,
      activeWorkspaceId,
      activeWorkspace,
      loading,
      login,
      register,
      logout,
      switchWorkspace,
      refreshMe,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
