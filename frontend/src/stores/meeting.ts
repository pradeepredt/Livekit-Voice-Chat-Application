import { create } from "zustand";
export type Panel = "people" | "chat" | "buddy" | null;
type UI = {
  panel: Panel;
  unread: number;
  open: (p: Panel) => void;
  receive: () => void;
  reset: () => void;
};
export const useUI = create<UI>((set) => ({
  panel: null,
  unread: 0,
  open: (p) =>
    set((s) => ({
      panel: s.panel === p ? null : p,
      unread: p === "chat" ? 0 : s.unread,
    })),
  receive: () =>
    set((s) => ({ unread: s.panel === "chat" ? 0 : s.unread + 1 })),
  reset: () => set({ panel: null, unread: 0 }),
}));
