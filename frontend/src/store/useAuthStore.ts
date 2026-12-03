import { create } from "zustand";
import type { User } from "../types/api";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: User | null;
  darkMode: boolean;
  setSession: (access: string, refresh: string, user: User) => void;
  clearSession: () => void;
  toggleDarkMode: () => void;
}

const STORAGE_KEY = "hidroagro_session_v1";
const THEME_KEY = "hidroagro_theme_v1";

function loadInitialSession(): Pick<AuthState, "accessToken" | "refreshToken" | "user"> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { accessToken: null, refreshToken: null, user: null };
    const parsed = JSON.parse(raw) as {
      accessToken?: string;
      refreshToken?: string;
      user?: User;
    };
    return {
      accessToken: parsed.accessToken ?? null,
      refreshToken: parsed.refreshToken ?? null,
      user: parsed.user ?? null,
    };
  } catch {
    return { accessToken: null, refreshToken: null, user: null };
  }
}

function loadInitialTheme(): boolean {
  try {
    return localStorage.getItem(THEME_KEY) === "dark";
  } catch {
    return false;
  }
}

const initial = loadInitialSession();
const initialDark = loadInitialTheme();

if (typeof document !== "undefined") {
  document.documentElement.classList.toggle("dark", initialDark);
}

export const useAuthStore = create<AuthState>((set) => ({
  ...initial,
  darkMode: initialDark,
  setSession: (accessToken, refreshToken, user) => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ accessToken, refreshToken, user }));
    set({ accessToken, refreshToken, user });
  },
  clearSession: () => {
    localStorage.removeItem(STORAGE_KEY);
    set({ accessToken: null, refreshToken: null, user: null });
  },
  toggleDarkMode: () =>
    set((state) => {
      const next = !state.darkMode;
      localStorage.setItem(THEME_KEY, next ? "dark" : "light");
      document.documentElement.classList.toggle("dark", next);
      return { darkMode: next };
    }),
}));
