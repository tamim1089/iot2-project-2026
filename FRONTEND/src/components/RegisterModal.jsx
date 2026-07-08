import { useEffect, useRef, useState } from 'react'
import { X, ScanFace, CircleCheck, Loader2, Camera } from 'lucide-react'

export default function RegisterModal({ student, command, reg, onClose }) {
  const videoRef = useRef(null)
  const [camErr, setCamErr] = useState('')

  const registered = reg?.registered
  const running = command?.action === 'register' && command?.status === 'running'
  const queued = command?.action === 'register' && command?.status === 'pending'
  const phase = registered ? 'done' : running ? 'capturing' : queued ? 'queued' : 'waiting'

  useEffect(() => {
    let stream
    navigator.mediaDevices?.getUserMedia({ video: { facingMode: 'user' } })
      .then(s => { stream = s; if (videoRef.current) videoRef.current.srcObject = s })
      .catch(() => setCamErr('Browser camera unavailable — preview is optional.'))
    return () => stream?.getTracks().forEach(t => t.stop())
  }, [])

  useEffect(() => {
    if (registered && videoRef.current?.srcObject)
      videoRef.current.srcObject.getTracks().forEach(t => t.stop())
  }, [registered])

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-ink/40 p-4" onClick={onClose}>
      <div className="w-full max-w-md bg-panel hair p-6 fadein" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2 text-accent">
            <ScanFace size={20} /><span className="font-semibold">Register {student.name}</span>
          </div>
          <button onClick={onClose} className="text-muted hover:text-ink"><X size={18} /></button>
        </div>

        <div className="relative aspect-square w-full bg-paper hair overflow-hidden grid place-items-center mb-4">
          <video ref={videoRef} autoPlay playsInline muted
            className="absolute inset-0 w-full h-full object-cover scale-x-[-1]" />
          {phase === 'done'
            ? <div className="absolute inset-0 grid place-items-center bg-ok text-paper">
                <div className="text-center"><CircleCheck size={48} className="mx-auto mb-2" />
                  <div className="font-semibold text-lg">Registered</div>
                  <div className="text-sm opacity-90">{reg?.sample_count || 5} samples captured</div></div>
              </div>
            : <div className="absolute bottom-0 inset-x-0 bg-ink/60 text-paper text-xs px-3 py-1.5 flex items-center gap-1.5">
                <Camera size={12} /> Browser preview — actual capture is the Pi camera
              </div>}
        </div>

        <div className="hair bg-paper px-4 py-3 flex items-center gap-2 text-sm">
          {phase === 'waiting' && <><Loader2 size={16} className="animate-spin text-accent" /><span>Sending command to the Pi…</span></>}
          {phase === 'queued' && <><Loader2 size={16} className="animate-spin text-accent" /><span>Queued — have <strong>{student.name}</strong> stand at the Pi camera.</span></>}
          {phase === 'capturing' && <><Loader2 size={16} className="animate-spin text-accent" /><span>Capturing on the Pi camera… look straight on, hold still.</span></>}
          {phase === 'done' && <><CircleCheck size={16} className="text-ok" /><span>Done — {student.name} is registered.</span></>}
        </div>
        {camErr && <p className="text-xs text-faint mt-2">{camErr}</p>}
      </div>
    </div>
  )
}
