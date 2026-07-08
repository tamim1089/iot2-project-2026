import { X } from 'lucide-react'
export default function Modal({ open, onClose, title, children, footer }) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4"
         style={{ background: 'rgba(28,25,23,0.32)' }} onClick={onClose}>
      <div className="bg-panel hair w-full max-w-md fadein" onClick={e => e.stopPropagation()}>
        <div className="hair-b px-5 py-3.5 flex items-center justify-between">
          <h3 className="text-lg font-semibold">{title}</h3>
          <button onClick={onClose} className="text-faint hover:text-ink"><X size={18} /></button>
        </div>
        <div className="p-5">{children}</div>
        {footer && <div className="hair-b px-5 py-3 flex justify-end gap-2 border-b-0 border-t border-line">{footer}</div>}
      </div>
    </div>
  )
}
