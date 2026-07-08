import { useEffect, useState, useCallback } from 'react'
import { supabase, configured } from '../lib/supabase'
import Button from '../components/Button'
import Modal from '../components/Modal'
import Field from '../components/Field'
import EmptyState from '../components/EmptyState'
import { CalendarDays, Plus, Pencil, Trash2 } from 'lucide-react'

const DEMO = [
  { id: 1, course_id: 'CEN425', session_code: 'S1', class_date: '2026-06-03', start_time: '10:00' },
  { id: 2, course_id: 'CEN425', session_code: 'S2', class_date: '2026-06-10', start_time: '10:00' },
]

export default function Sessions() {
  const [rows, setRows] = useState([])
  const [modal, setModal] = useState(null)
  const [form, setForm] = useState({ course_id: 'CEN425', session_code: '', class_date: '', start_time: '10:00' })
  const [confirm, setConfirm] = useState(null)
  const [msg, setMsg] = useState('')

  const load = useCallback(async () => {
    if (!configured) { setRows(DEMO); return }
    const { data } = await supabase.from('sessions').select('*').order('class_date')
    setRows(data || [])
  }, [])
  useEffect(() => { load() }, [load])

  function flash(t) { setMsg(t); setTimeout(() => setMsg(''), 4000) }
  function openAdd() { setForm({ course_id: 'CEN425', session_code: '', class_date: '', start_time: '10:00' }); setModal({ mode: 'add' }) }
  function openEdit(r) { setForm(r); setModal({ mode: 'edit', data: r }) }

  async function save() {
    if (!configured) { setModal(null); flash('Demo mode — connect Supabase to persist.'); return }
    if (modal.mode === 'add') {
      const { error } = await supabase.from('sessions').insert(form)
      if (error) return flash(error.message)
    } else {
      const { error } = await supabase.from('sessions').update({
        class_date: form.class_date, start_time: form.start_time, session_code: form.session_code,
      }).eq('id', modal.data.id)
      if (error) return flash(error.message)
    }
    setModal(null); load(); flash('Saved.')
  }
  async function remove(r) {
    if (!configured) { setConfirm(null); flash('Demo mode.'); return }
    await supabase.from('sessions').delete().eq('id', r.id)
    setConfirm(null); load(); flash('Session removed.')
  }

  return (
    <div className="p-8 max-w-4xl">
      <header className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold">Sessions</h1>
          <p className="text-sm text-muted mt-0.5">Class meetings — start times drive QR emailing and lateness</p>
        </div>
        <Button onClick={openAdd}><span className="inline-flex items-center gap-1.5"><Plus size={15} /> Add session</span></Button>
      </header>

      {msg && <div className="mb-4 hair bg-accent/5 text-accent text-sm px-4 py-2.5 fadein">{msg}</div>}

      <div className="bg-panel hair">
        <div className="grid grid-cols-[1fr_1fr_1fr_1fr_auto] gap-4 px-5 py-2.5 hair-b text-xs uppercase tracking-wider text-faint">
          <span>Course</span><span>Session</span><span>Date</span><span>Start</span><span></span>
        </div>
        {rows.length === 0
          ? <EmptyState icon={CalendarDays} title="No sessions yet" hint="Add a class session with its date and start time." />
          : rows.map(r => (
            <div key={r.id} className="grid grid-cols-[1fr_1fr_1fr_1fr_auto] gap-4 px-5 py-3 hair-b last:border-0 row-hover items-center">
              <span className="text-sm font-medium">{r.course_id}</span>
              <span className="text-sm text-muted tnum">{r.session_code}</span>
              <span className="text-sm text-muted tnum">{r.class_date}</span>
              <span className="text-sm text-muted tnum">{r.start_time}</span>
              <div className="flex items-center gap-1 justify-end">
                <button onClick={() => openEdit(r)} className="p-1.5 text-muted hover:text-ink hover:bg-ink/5"><Pencil size={15} /></button>
                <button onClick={() => setConfirm(r)} className="p-1.5 text-muted hover:text-danger hover:bg-danger/5"><Trash2 size={15} /></button>
              </div>
            </div>
          ))}
      </div>

      <Modal open={!!modal} onClose={() => setModal(null)}
        title={modal?.mode === 'add' ? 'Add session' : 'Edit session'}
        footer={<><Button variant="ghost" onClick={() => setModal(null)}>Cancel</Button><Button onClick={save}>Save</Button></>}>
        <Field label="Course" value={form.course_id} onChange={e => setForm({ ...form, course_id: e.target.value })} />
        <Field label="Session code" value={form.session_code} onChange={e => setForm({ ...form, session_code: e.target.value })} placeholder="S3" />
        <Field label="Class date" type="date" value={form.class_date} onChange={e => setForm({ ...form, class_date: e.target.value })} />
        <Field label="Start time (HH:MM)" value={form.start_time} onChange={e => setForm({ ...form, start_time: e.target.value })} placeholder="10:00" />
      </Modal>

      <Modal open={!!confirm} onClose={() => setConfirm(null)} title="Remove session?"
        footer={<><Button variant="ghost" onClick={() => setConfirm(null)}>Cancel</Button><Button variant="danger" onClick={() => remove(confirm)}>Remove</Button></>}>
        <p className="text-sm text-muted">Remove session <strong className="text-ink">{confirm?.session_code}</strong> ({confirm?.class_date})?</p>
      </Modal>
    </div>
  )
}
