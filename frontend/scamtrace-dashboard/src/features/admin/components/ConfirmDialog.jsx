import { useEffect, useRef } from 'react'

/** Modal confirmation for important admin changes. */
export default function ConfirmDialog({ title, message, confirmLabel, danger = false, busy, onConfirm, onCancel }) {
  const cancelRef = useRef(null)

  useEffect(() => {
    cancelRef.current?.focus()
    function onKey(event) {
      if (event.key === 'Escape' && !busy) onCancel()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [busy, onCancel])

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-st-navy/30 px-4" role="presentation">
      <div role="dialog" aria-modal="true" aria-labelledby="confirm-title"
           className="w-full max-w-md space-y-4 rounded-xl bg-white p-6 shadow-xl ring-1 ring-st-container">
        <h2 id="confirm-title" className="font-manrope text-lg font-bold text-st-navy">{title}</h2>
        <p className="text-sm leading-6 text-st-muted">{message}</p>
        <div className="flex justify-end gap-3">
          <button ref={cancelRef} type="button" onClick={onCancel} disabled={busy}
                  className="rounded-lg bg-st-low px-4 py-2 text-sm font-semibold text-st-navy hover:bg-st-container disabled:opacity-60">
            Cancel
          </button>
          <button type="button" onClick={onConfirm} disabled={busy}
                  className={`rounded-lg px-4 py-2 text-sm font-semibold text-white disabled:opacity-60 ${
                    danger ? 'bg-st-error hover:bg-[#93000a]' : 'bg-st-navy hover:bg-st-blue-dark'
                  }`}>
            {busy ? 'Saving…' : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}
