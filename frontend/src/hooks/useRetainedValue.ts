import { useState } from "react";

/** Mantiene l'ultimo valore non nullo, così il contenuto resta visibile durante l'uscita. */
export function useRetainedValue<T>(value: T | null | undefined): T | null {
  const [retained, setRetained] = useState<T | null>(value ?? null);
  if (value != null && value !== retained) setRetained(value);
  return value ?? retained;
}
