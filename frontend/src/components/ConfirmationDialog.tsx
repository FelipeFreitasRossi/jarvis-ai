import { AnimatePresence, motion } from "framer-motion";
import { ShieldAlert } from "lucide-react";
import type { ConfirmationRequest } from "../types";

export function ConfirmationDialog({
  requests,
  onResolve,
}: {
  requests: ConfirmationRequest[];
  onResolve: (id: string, approved: boolean) => void;
}) {
  const current = requests[0];
  return (
    <AnimatePresence>
      {current && (
        <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <motion.div
            className="modal"
            role="alertdialog"
            aria-labelledby="confirm-title"
            initial={{ scale: 0.94, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0.96, opacity: 0 }}
          >
            <div className="modal__icon">
              <ShieldAlert size={28} />
            </div>
            <h2 id="confirm-title">Confirmação necessária</h2>
            <p className="modal__summary">{current.summary}</p>
            <div className="modal__meta">
              Ferramenta <code>{current.tool}</code> · nível <strong>{current.level.toUpperCase()}</strong>
            </div>
            <pre className="modal__args">{JSON.stringify(current.arguments, null, 2)}</pre>
            <div className="modal__actions">
              <button className="btn btn--ghost" onClick={() => onResolve(current.id, false)}>
                Negar
              </button>
              <button className="btn btn--danger" onClick={() => onResolve(current.id, true)}>
                Autorizar
              </button>
            </div>
            <p className="muted small">Sem resposta, a ação é cancelada automaticamente.</p>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
