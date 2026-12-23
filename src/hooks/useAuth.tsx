"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
  type ReactNode,
} from "react";
import {
  apiFetch,
  clearStoredTokens,
  extractErrorMessage,
  getStoredTokens,
  notifyBlueprintsUpdated,
  setStoredTokens,
} from "@/lib/api";

export interface AuthUser {
  id: string;
  uid: string;
  email: string;
  displayName: string;
  photoURL: string | null;
  plan: string;
  emailVerified: boolean;
  authProvider: string;
  createdAt: string;
  savedBlueprintsCount: number;
}

interface AuthContextType {
  user: AuthUser | null;
  loading: boolean;
  signInWithEmail: (email: string, password: string) => Promise<{ error: string | null }>;
  signUpWithEmail: (
    email: string,
    password: string,
    fullName?: string
  ) => Promise<{ error: string | null; requiresVerification?: boolean }>;
  signInWithGoogle: (idToken?: string) => Promise<{ error: string | null }>;
  signOut: () => Promise<void>;
  resetPassword: (email: string) => Promise<{ error: string | null }>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

function mapUser(raw: Record<string, unknown>): AuthUser {
  const id = String(raw.id || "");
  return {
    id,
    uid: id,
    email: String(raw.email || ""),
    displayName: String(raw.displayName || raw.display_name || ""),
    photoURL: (raw.photoURL || raw.photo_url || null) as string | null,
    plan: String(raw.plan || "free"),
    emailVerified: Boolean(raw.emailVerified ?? raw.email_verified ?? false),
    authProvider: String(raw.authProvider || raw.auth_provider || "password"),
    createdAt: String(raw.createdAt || raw.created_at || new Date().toISOString()),
    savedBlueprintsCount: Number(raw.savedBlueprintsCount ?? raw.saved_blueprints_count ?? 0),
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    const tokens = getStoredTokens();
    if (!tokens?.accessToken) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const res = await apiFetch("/api/auth/me");
      if (!res.ok) {
        clearStoredTokens();
        setUser(null);
      } else {
        const data = await res.json();
        setUser(mapUser(data));
      }
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const signInWithEmail = useCallback(async (email: string, password: string) => {
    try {
      const res = await apiFetch(
        "/api/auth/signin",
        {
          method: "POST",
          body: JSON.stringify({ email, password }),
        },
        { auth: false, retryOn401: false }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        return { error: extractErrorMessage(data, "Email or password is incorrect") };
      }
      if (data.accessToken && data.refreshToken) {
        setStoredTokens({
          accessToken: data.accessToken,
          refreshToken: data.refreshToken,
        });
      }
      if (data.user) {
        setUser(mapUser(data.user));
      }
      notifyBlueprintsUpdated();
      return { error: null };
    } catch {
      return { error: "Network error. Make sure the Python backend is running." };
    }
  }, []);

  const signUpWithEmail = useCallback(
    async (email: string, password: string, fullName: string = "") => {
      try {
        const res = await apiFetch(
          "/api/auth/signup",
          {
            method: "POST",
            body: JSON.stringify({ email, password, fullName }),
          },
          { auth: false, retryOn401: false }
        );
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          return { error: extractErrorMessage(data, "Could not create account") };
        }
        if (data.requiresVerification) {
          return { error: null, requiresVerification: true };
        }
        if (data.accessToken && data.refreshToken) {
          setStoredTokens({
            accessToken: data.accessToken,
            refreshToken: data.refreshToken,
          });
        }
        if (data.user) {
          setUser(mapUser(data.user));
        }
        notifyBlueprintsUpdated();
        return { error: null, requiresVerification: false };
      } catch {
        return { error: "Network error. Make sure the Python backend is running." };
      }
    },
    []
  );

  const signInWithGoogle = useCallback(async (idToken?: string) => {
    if (!idToken) {
      return {
        error:
          "Google OAuth requires a Google ID token and GOOGLE_CLIENT_ID configured on the Python backend. Please use email sign-in.",
      };
    }
    try {
      const res = await apiFetch(
        "/api/auth/google",
        {
          method: "POST",
          body: JSON.stringify({ idToken }),
        },
        { auth: false, retryOn401: false }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        return { error: extractErrorMessage(data, "Google sign-in failed") };
      }
      if (data.accessToken && data.refreshToken) {
        setStoredTokens({
          accessToken: data.accessToken,
          refreshToken: data.refreshToken,
        });
      }
      if (data.user) {
        setUser(mapUser(data.user));
      }
      notifyBlueprintsUpdated();
      return { error: null };
    } catch {
      return { error: "Network error. Make sure the Python backend is running." };
    }
  }, []);

  const signOut = useCallback(async () => {
    const tokens = getStoredTokens();
    try {
      await apiFetch(
        "/api/auth/signout",
        {
          method: "POST",
          body: JSON.stringify({ refreshToken: tokens?.refreshToken || null }),
        },
        { auth: false, retryOn401: false }
      );
    } catch {
      // Clear local session even if backend is offline
    } finally {
      clearStoredTokens();
      setUser(null);
      notifyBlueprintsUpdated();
    }
  }, []);

  const resetPassword = useCallback(async (email: string) => {
    try {
      const res = await apiFetch(
        "/api/auth/forgot-password",
        {
          method: "POST",
          body: JSON.stringify({ email }),
        },
        { auth: false, retryOn401: false }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        return { error: extractErrorMessage(data, "Could not request password reset") };
      }
      return { error: null };
    } catch {
      return { error: "Network error. Make sure the Python backend is running." };
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        signInWithEmail,
        signUpWithEmail,
        signInWithGoogle,
        signOut,
        resetPassword,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
