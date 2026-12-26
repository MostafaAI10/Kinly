import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import {
  api,
  loadSession,
  onSessionChange,
  sessionFromTokens,
  setSession,
  type Session,
} from "./api";
import type { AuthTokens, User } from "./types";

type RegisterInput = {
  role: "family" | "caregiver";
  full_name: string;
  phone: string;
  email: string;
  password: string;
  language: "en" | "ar";
};

type Auth = {
  /** False until the saved session has been read in the browser. */
  ready: boolean;
  user: User | null;
  login: (identifier: string, password: string) => Promise<User>;
  register: (input: RegisterInput) => Promise<AuthTokens>;
  logout: () => Promise<void>;
  updateUser: (user: User) => void;
};

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [current, setCurrent] = useState<Session | null>(null);

  useEffect(() => {
    setCurrent(loadSession());
    setReady(true);
    return onSessionChange(setCurrent);
  }, []);

  const login = useCallback(async (identifier: string, password: string) => {
    const tokens = await api<AuthTokens>("/auth/login", {
      method: "POST",
      body: { identifier, password },
      auth: false,
    });
    setSession(sessionFromTokens(tokens));
    return tokens.user;
  }, []);

  const register = useCallback(async (input: RegisterInput) => {
    const tokens = await api<AuthTokens>("/auth/register", {
      method: "POST",
      body: input,
      auth: false,
    });
    setSession(sessionFromTokens(tokens));
    return tokens;
  }, []);

  const logout = useCallback(async () => {
    const session = loadSession();
    try {
      if (session)
        await api("/auth/logout", {
          method: "POST",
          body: { refresh_token: session.refreshToken },
        });
    } catch {
      // Signing out locally still works when the server cannot be reached.
    }
    setSession(null);
  }, []);

  const updateUser = useCallback((user: User) => {
    const session = loadSession();
    if (session) setSession({ ...session, user });
  }, []);

  const value = useMemo<Auth>(
    () => ({ ready, user: current?.user ?? null, login, register, logout, updateUser }),
    [ready, current, login, register, logout, updateUser],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth must be used inside AuthProvider");
  return auth;
}
