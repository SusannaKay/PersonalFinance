import type { CSSProperties } from "react";
import { useRetainedValue } from "../../hooks/useRetainedValue";

/* Toast "Annulla" per le cancellazioni differite (vedi useUndoableDelete). */

type UndoToastProps = {
  visible: boolean;
  message: string | null;
  timerKey: number;
  durationMs: number;
  onUndo: () => void;
};

export function UndoToast({ visible, message, timerKey, durationMs, onUndo }: UndoToastProps) {
  const shownMessage = useRetainedValue(message);
  return (
    <div
      className="undo-toast"
      data-state={visible ? "visible" : "hidden"}
      role="status"
      aria-live="polite"
      inert={!visible}
      style={{ "--undo-duration": `${durationMs}ms` } as CSSProperties}
    >
      <span className="undo-toast__message">{shownMessage}</span>
      <button type="button" className="undo-toast__action" onClick={onUndo}>
        Annulla
      </button>
      <span key={timerKey} className="undo-toast__timer" aria-hidden />
    </div>
  );
}

export default UndoToast;
