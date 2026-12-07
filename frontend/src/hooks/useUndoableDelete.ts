import { useCallback, useEffect, useMemo, useRef, useState } from "react";

/*
 * Cancellazione con "Annulla" al posto di window.confirm:
 * l'elemento sparisce subito, la richiesta al server parte dopo `delayMs`
 * (o subito se si elimina altro o si lascia la pagina).
 */

type Pending<K> = { id: K; message: string; key: number };

export function useUndoableDelete<K>(commit: (id: K) => Promise<void>, delayMs = 5000) {
  const [pending, setPending] = useState<Pending<K> | null>(null);
  const [committing, setCommitting] = useState<K[]>([]);
  const pendingRef = useRef<Pending<K> | null>(null);
  const timerRef = useRef<number | undefined>(undefined);
  const keyRef = useRef(0);
  const commitRef = useRef(commit);
  useEffect(() => {
    commitRef.current = commit;
  });

  const flush = useCallback(() => {
    const current = pendingRef.current;
    if (!current) return;
    window.clearTimeout(timerRef.current);
    pendingRef.current = null;
    setPending(null);
    setCommitting((ids) => [...ids, current.id]);
    void commitRef.current(current.id)
      .catch(() => undefined)
      .finally(() => setCommitting((ids) => ids.filter((id) => id !== current.id)));
  }, []);

  const request = useCallback(
    (id: K, message: string) => {
      flush();
      keyRef.current += 1;
      const next = { id, message, key: keyRef.current };
      pendingRef.current = next;
      setPending(next);
      timerRef.current = window.setTimeout(flush, delayMs);
    },
    [delayMs, flush]
  );

  const undo = useCallback(() => {
    window.clearTimeout(timerRef.current);
    pendingRef.current = null;
    setPending(null);
  }, []);

  // Lasciando la pagina, l'eliminazione in attesa viene confermata.
  useEffect(() => () => flush(), [flush]);

  const hiddenIds = useMemo(() => {
    const ids = new Set<K>(committing);
    if (pending) ids.add(pending.id);
    return ids;
  }, [committing, pending]);

  return {
    hiddenIds,
    request,
    toast: {
      visible: pending !== null,
      message: pending?.message ?? null,
      timerKey: pending?.key ?? 0,
      durationMs: delayMs,
      onUndo: undo,
    },
  };
}
