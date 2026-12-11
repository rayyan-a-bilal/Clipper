/** Toasts + the Activity dock's notification inbox (card R1).
 *
 * Toast discipline mirrors the Jinja surface: one shared 10 s auto-clear
 * (static/mutations.js parity), green for success / red for failure,
 * manual dismiss always available. Notes are the persistent inbox —
 * deletions and errors land there (R-b: "error/deletion inbox") instead
 * of vanishing with the toast. */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

export type NoteKind = "ok" | "err";

export interface Toast {
  id: number;
  kind: NoteKind;
  text: string;
}

export interface Note extends Toast {
  at: string;
}

interface NotifyApi {
  toasts: Toast[];
  notes: Note[];
  unread: number;
  toast: (text: string, kind: NoteKind) => void;
  note: (text: string, kind: NoteKind) => void;
  dismiss: (id: number) => void;
  markRead: () => void;
}

const Ctx = createContext<NotifyApi | null>(null);

export function useNotify(): NotifyApi {
  const api = useContext(Ctx);
  if (!api) throw new Error("useNotify outside NotifyProvider");
  return api;
}

let nextId = 1;

export function NotifyProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [notes, setNotes] = useState<Note[]>([]);
  const [unread, setUnread] = useState(0);
  const timers = useRef<Map<number, ReturnType<typeof setTimeout>>>(new Map());

  useEffect(() => {
    const map = timers.current;
    return () => {
      map.forEach((t) => clearTimeout(t));
      map.clear();
    };
  }, []);

  const dismiss = useCallback((id: number) => {
    setToasts((ts) => ts.filter((t) => t.id !== id));
    const t = timers.current.get(id);
    if (t) {
      clearTimeout(t);
      timers.current.delete(id);
    }
  }, []);

  const push = useCallback(
    (text: string, kind: NoteKind, persist: boolean) => {
      const id = nextId++;
      const at = new Date().toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      });
      setToasts((ts) => [...ts.slice(-4), { id, kind, text }]);
      if (persist) {
        setNotes((ns) => [{ id, kind, text, at }, ...ns].slice(0, 50));
        setUnread((n) => n + 1);
      }
      timers.current.set(
        id,
        setTimeout(() => dismiss(id), 10_000),
      );
    },
    [dismiss],
  );

  const toast = useCallback(
    (text: string, kind: NoteKind) => push(text, kind, false),
    [push],
  );
  const note = useCallback(
    (text: string, kind: NoteKind) => push(text, kind, true),
    [push],
  );
  const markRead = useCallback(() => setUnread(0), []);

  return (
    <Ctx.Provider value={{ toasts, notes, unread, toast, note, dismiss, markRead }}>
      {children}
    </Ctx.Provider>
  );
}