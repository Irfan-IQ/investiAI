import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { CheckCircle2, CircleX, Info, TriangleAlert, X } from "lucide-react";
import clsx from "clsx";

export type ToastTone = "info" | "success" | "warn" | "error";
export interface Toast {
  id: number;
  tone: ToastTone;
  title?: string;
  message: string;
  durationMs?: number;
}

/**
 * Minimal toast model shared by App. Returned as a tuple of { toasts, pushToast,
 * dismissToast } from `useToasts`, then handed to `<ToastStack />` for rendering.
 * Kept out of a React context to avoid re-render churn across the whole tree.
 */
export function useToasts() {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const idRef = useRef(1);
  const dismissToast = useCallback((id: number) => {
    setToasts(current => current.filter(item => item.id !== id));
  }, []);
  const pushToast = useCallback((toast: Omit<Toast, "id">) => {
    const id = idRef.current++;
    setToasts(current => [...current, { id, ...toast }]);
    return id;
  }, []);
  return { toasts, pushToast, dismissToast };
}

const ICONS: Record<ToastTone, typeof CheckCircle2> = {
  info: Info,
  success: CheckCircle2,
  warn: TriangleAlert,
  error: CircleX,
};

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: number) => void }) {
  const reduce = useReducedMotion();
  const Icon = ICONS[toast.tone];
  const duration = toast.durationMs ?? 5200;
  useEffect(() => {
    if (duration <= 0) return;
    const timer = window.setTimeout(() => onDismiss(toast.id), duration);
    return () => window.clearTimeout(timer);
  }, [duration, onDismiss, toast.id]);
  return (
    <motion.li
      layout
      className={clsx("toast", `toast--${toast.tone}`)}
      initial={reduce ? false : { opacity: 0, x: 24, scale: .96 }}
      animate={{ opacity: 1, x: 0, scale: 1 }}
      exit={reduce ? { opacity: 0 } : { opacity: 0, x: 24, scale: .96, transition: { duration: .16 } }}
      transition={{ type: "spring", stiffness: 420, damping: 32 }}
    >
      <span className="toast__icon" aria-hidden="true"><Icon size={18} /></span>
      <div className="toast__body">
        {toast.title ? <strong className="toast__title">{toast.title}</strong> : null}
        <span className="toast__message">{toast.message}</span>
      </div>
      <button
        type="button"
        className="toast__close"
        aria-label="Dismiss notification"
        onClick={() => onDismiss(toast.id)}
      >
        <X size={15} />
      </button>
      {duration > 0 && !reduce ? (
        <motion.span
          className="toast__progress"
          aria-hidden="true"
          initial={{ scaleX: 1 }}
          animate={{ scaleX: 0 }}
          transition={{ duration: duration / 1000, ease: "linear" }}
        />
      ) : null}
    </motion.li>
  );
}

export function ToastStack({ toasts, onDismiss }: { toasts: Toast[]; onDismiss: (id: number) => void }) {
  return (
    <ul
      className="toast-stack"
      role="status"
      aria-live="polite"
      aria-relevant="additions"
      aria-atomic="false"
    >
      <AnimatePresence initial={false}>
        {toasts.map(toast => (
          <ToastItem key={toast.id} toast={toast} onDismiss={onDismiss} />
        ))}
      </AnimatePresence>
    </ul>
  );
}
