/** Products picked for side-by-side comparison (two at most), shared by every screen. */
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';

export type Picked = { id: string; name: string; brand: string };

type CompareState = {
  picked: Picked[];
  toggle: (p: Picked) => void;
  isPicked: (id: string) => boolean;
  clear: () => void;
};

const MAX = 2;
const CompareContext = createContext<CompareState | null>(null);

export function CompareProvider({ children }: { children: ReactNode }) {
  const [picked, setPicked] = useState<Picked[]>([]);
  const toggle = useCallback((p: Picked) => {
    setPicked((current) => {
      if (current.some((c) => c.id === p.id)) return current.filter((c) => c.id !== p.id);
      // A third pick replaces the oldest one.
      return [...current, p].slice(-MAX);
    });
  }, []);
  const value = useMemo(
    () => ({
      picked,
      toggle,
      isPicked: (id: string) => picked.some((p) => p.id === id),
      clear: () => setPicked([]),
    }),
    [picked, toggle],
  );
  return <CompareContext.Provider value={value}>{children}</CompareContext.Provider>;
}

export function useCompare(): CompareState {
  const state = useContext(CompareContext);
  if (!state) throw new Error('useCompare must be used inside CompareProvider');
  return state;
}
