import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { User, Workspace } from "@/types";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: User | null;
  workspace: Workspace | null;
  isAuthenticated: boolean;
  setSession: (payload: {
    access_token: string;
    refresh_token: string;
    user: User;
    workspace: Workspace;
  }) => void;
  setUser: (user: User) => void;
  setWorkspace: (workspace: Workspace) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      workspace: null,
      isAuthenticated: false,
      setSession: ({ access_token, refresh_token, user, workspace }) =>
        set({
          accessToken: access_token,
          refreshToken: refresh_token,
          user,
          workspace,
          isAuthenticated: true,
        }),
      setUser: (user) => set({ user }),
      setWorkspace: (workspace) => set({ workspace }),
      clearSession: () =>
        set({
          accessToken: null,
          refreshToken: null,
          user: null,
          workspace: null,
          isAuthenticated: false,
        }),
    }),
    {
      name: "flowforge-auth",
      partialize: (state) => ({
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        user: state.user,
        workspace: state.workspace,
        isAuthenticated: state.isAuthenticated,
      }),
    }
  )
);
