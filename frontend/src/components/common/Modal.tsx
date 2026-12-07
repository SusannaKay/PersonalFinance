import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

/*
 * Modale con:
 * - entrata/uscita sullo stesso percorso, ancorata al punto che l'ha aperta
 *   (ultimo pointerdown o elemento col focus);
 * - transizioni interrompibili: riaprire durante la chiusura inverte il moto
 *   dal valore corrente;
 * - Esc per chiudere, focus intrappolato nel foglio e restituito alla chiusura.
 */

const EXIT_MS = 320;
const POINTER_FRESH_MS = 800;
const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

let lastPointer: { x: number; y: number; time: number } | null = null;
if (typeof window !== "undefined") {
  window.addEventListener(
    "pointerdown",
    (event) => {
      lastPointer = { x: event.clientX, y: event.clientY, time: performance.now() };
    },
    { capture: true, passive: true }
  );
}

type ModalProps = {
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  sheetClassName?: string;
  labelledBy?: string;
  label?: string;
};

export function Modal({ open, onClose, children, sheetClassName = "", labelledBy, label }: ModalProps) {
  const [mounted, setMounted] = useState(open);
  const [entered, setEntered] = useState(false);
  if (open && !mounted) setMounted(true);

  const sheetRef = useRef<HTMLElement>(null);
  const returnFocusRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  // Entrata: calcola l'origine prima del paint, poi passa a "open" al frame successivo.
  useLayoutEffect(() => {
    if (!open || !mounted || entered) return;
    const sheet = sheetRef.current;
    if (!sheet) return;

    if (!returnFocusRef.current && document.activeElement instanceof HTMLElement) {
      returnFocusRef.current = document.activeElement;
    }

    const rect = sheet.getBoundingClientRect();
    const scale = parseFloat(getComputedStyle(sheet).scale) || 1;
    const width = rect.width / scale;
    const height = rect.height / scale;
    const left = rect.left + rect.width / 2 - width / 2;
    const top = rect.top + rect.height / 2 - height / 2;

    let origin: { x: number; y: number } | null = null;
    if (lastPointer && performance.now() - lastPointer.time < POINTER_FRESH_MS) {
      origin = { x: lastPointer.x, y: lastPointer.y };
    } else if (returnFocusRef.current && returnFocusRef.current !== document.body) {
      const trigger = returnFocusRef.current.getBoundingClientRect();
      origin = { x: trigger.left + trigger.width / 2, y: trigger.top + trigger.height / 2 };
    }
    sheet.style.transformOrigin = origin ? `${origin.x - left}px ${origin.y - top}px` : "";

    if (!sheet.contains(document.activeElement)) {
      sheet.focus({ preventScroll: true });
    }

    const frame = requestAnimationFrame(() => setEntered(true));
    return () => cancelAnimationFrame(frame);
  }, [open, mounted, entered]);

  // Uscita: smonta dopo la transizione e restituisce il focus a chi ha aperto.
  useEffect(() => {
    if (open) return;
    const trigger = returnFocusRef.current;
    returnFocusRef.current = null;
    if (trigger && document.contains(trigger)) trigger.focus({ preventScroll: true });
    if (!mounted) return;
    const timer = window.setTimeout(() => {
      setMounted(false);
      setEntered(false);
    }, EXIT_MS);
    return () => window.clearTimeout(timer);
  }, [open, mounted]);

  // Esc, focus trap e blocco dello scroll di sfondo mentre è aperta.
  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab" || !sheetRef.current) return;
      const focusable = Array.from(sheetRef.current.querySelectorAll<HTMLElement>(FOCUSABLE));
      if (!focusable.length) {
        event.preventDefault();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const active = document.activeElement;
      if (event.shiftKey && (active === first || active === sheetRef.current)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [open]);

  if (!mounted) return null;

  return (
    <div
      className="daily-transactions-modal modal-root"
      data-state={open && entered ? "open" : "closed"}
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget) onCloseRef.current();
      }}
    >
      <section
        ref={sheetRef}
        className={`daily-transactions-sheet modal-sheet ${sheetClassName}`.trim()}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        aria-label={labelledBy ? undefined : label}
        tabIndex={-1}
        style={{ outline: "none" }}
      >
        {children}
      </section>
    </div>
  );
}

export default Modal;
