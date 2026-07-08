import { useEffect, useState, useCallback } from 'react'
import { supabase, configured } from '../lib/supabase'
import Badge from '../components/Badge'
import Button from '../components/Button'
import Modal from '../components/Modal'
import Field from '../components/Field'
import EmptyState from '../components/EmptyState'
import RegisterModal from '../components/RegisterModal'
import { Users, Plus, Pencil, Trash2, ScanFace, CircleCheck } from 'lucide-react'

const DEMO = [
  { student_id: '1094846', name: 'Ayman Hanoun', email: 'ayman1532006@gmail.com', course_id: 'CEN425' },
  { student_id: '1091735', name: 'Ali Al Dhaheri', email: 'csc406.ali.1091735@gmail.com', course_id: 'CEN425' },
  { student_id: '1094004', name: 'Abdulrahman Tameem', email: 'crazyasscop@gmail.com', course_id: 'CEN425' },
]

export default function Students() {
  const [rows, setRows] = useState([])
  const [regs, setRegs] = useState({})
  const [cmds, setCmds] = useState({})
  const [modal, setModal] = useState(null)
  const [form, setForm] = useState({ student_id: '', name: '', email: '', course_id: 'CEN425' })
  const [confirm, setConfirm] = useState(null)
  const [registering, setRegistering] = useState(null)
  const [msg, setMsg] = useState('')

  const load = useCallback(async () => {
    if (!configured) {
      setRows(DEMO)
      setRegs({ '1091735': { registered: true, sample_count: 5, registered_at: new Date().toISOString() } })
      return
    }
    const [{ data: st }, { data: rg }, { data: cm }] = await Promise.all([
      supabase.from('students').select('*').order('name'),
      supabase.from('registrations').select('*'),
      supabase.from('commands').select('*').in('status', ['pending', 'running']),
    ])
    setRows(st || [])
    setRegs(Object.fromEntries((rg || []).map(r => [r.student_id, r])))
    setCmds(Object.fromEntries((cm || []).map(c => [c.student_id, c])))
  }, [])

  useEffect(() => {
    load()
    if (!configured) return
    const ch = supabase.channel('students-page')
      .on('postgres_changes', { event: '*', schema: 'public', table: 'registrations' }, load)
      .on('postgres_changes', { event: '*', schema: 'public', table: 'commands' }, load)
      .subscribe()
    return () => supabase.removeChannel(ch)
  }, [load])

  function openAdd() { setForm({ student_id: '', name: '', email: '', course_id: 'CEN425' }); setModal({ mode: 'add' }) }
  function openEdit(r) { setForm(r); setModal({ mode: 'edit', data: r }) }

  async function save() {
    if (!configured) { setModal(null); flash('Demo mode — connect Supabase to persist.'); return }
    if (modal.mode === 'add') {
      const { error } = await supabase.from('students').insert(form)
      if (!error) await supabase.from('registrations').insert({ student_id: form.student_id, registered: false, sample_count: 0 })
      if (error) return flash(error.message)
    } else {
      const { error } = await supabase.from('students').update({
        name: form.name, email: form.email, course_id: form.course_id,
      }).eq('student_id', modal.data.student_id)
      if (error) return flash(error.message)
    }
    setModal(null); load(); flash('Saved.')
  }

  async function remove(r) {
    if (!configured) { setConfirm(null); flash('Demo mode — connect Supabase to persist.'); return }
    await supabase.from('commands').insert({ action: 'remove_face', student_id: r.student_id })
    const { error } = await supabase.from('students').delete().eq('student_id', r.student_id)
    setConfirm(null)
    if (error) return flash(error.message)
    load(); flash(`Removed ${r.name}.`)
  }

  async function requestRegister(r) {
    if (!configured) { flash('Demo mode — connect Supabase to queue the Pi.'); return }
    setRegistering(r)
    const { error } = await supabase.from('commands').insert({ action: 'register', student_id: r.student_id })
    if (error) return flash(error.message)
    load()
  }

  function flash(t) { setMsg(t); setTimeout(() => setMsg(''), 4000) }

  return (
    <div className="p-8 max-w-6xl">
      <header className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold">Students</h1>
          <p className="text-sm text-muted mt-0.5">Roster, face-registration status, and controls</p>
        </div>
        <Button onClick={openAdd}><span className="inline-flex items-center gap-1.5"><Plus size={15} /> Add student</span></Button>
      </header>

      {msg && <div className="mb-4 hair bg-accent/5 text-accent text-sm px-4 py-2.5 fadein">{msg}</div>}

      <div className="bg-panel hair">
        <div className="grid grid-cols-[1.4fr_1fr_1.6fr_1fr_auto] gap-4 px-5 py-2.5 hair-b text-xs uppercase tracking-wider text-faint">
          <span>Name</span><span>ID</span><span>Email</span><span>Face status</span><span></span>
        </div>
        {rows.length === 0
          ? <EmptyState icon={Users} title="No students yet" hint="Add students or run the roster sync from the Pi." />
          : rows.map(r => {
              const reg = regs[r.student_id]
              const pending = cmds[r.student_id]
              return (
                <div key={r.student_id} className="grid grid-cols-[1.4fr_1fr_1.6fr_1fr_auto] gap-4 px-5 py-3 hair-b last:border-0 row-hover items-center">
                  <span className="text-sm font-medium">{r.name}</span>
                  <span className="text-sm text-muted tnum">{r.student_id}</span>
                  <span className="text-sm text-muted truncate">{r.email || <span className="text-faint">—</span>}</span>
                  <span>
                    {pending ? <Badge tone="accent"><span className="live-dot">●</span> {pending.action === 'register' ? 'Registering…' : 'Working…'}</Badge>
                      : reg?.registered ? <Badge tone="ok"><CircleCheck size={11} /> Registered</Badge>
                      : <Badge tone="warn">Not registered</Badge>}
                  </span>
                  <div className="flex items-center gap-1 justify-end">
                    <button title="Register face" onClick={() => requestRegister(r)}
                      className="p-1.5 text-muted hover:text-accent hover:bg-accent/5 transition-colors"><ScanFace size={16} /></button>
                    <button title="Edit" onClick={() => openEdit(r)}
                      className="p-1.5 text-muted hover:text-ink hover:bg-ink/5 transition-colors"><Pencil size={15} /></button>
                    <button title="Remove" onClick={() => setConfirm(r)}
                      className="p-1.5 text-muted hover:text-danger hover:bg-danger/5 transition-colors"><Trash2 size={15} /></button>
                  </div>
                </div>
              )
            })}
      </div>

      {registering && <RegisterModal student={registering}
        command={cmds[registering.student_id]} reg={regs[registering.student_id]}
        onClose={() => setRegistering(null)} />}

      <Modal open={!!modal} onClose={() => setModal(null)}
        title={modal?.mode === 'add' ? 'Add student' : 'Edit student'}
        footer={<>
          <Button variant="ghost" onClick={() => setModal(null)}>Cancel</Button>
          <Button onClick={save}>Save</Button>
        </>}>
        <Field label="Student ID" value={form.student_id}
          onChange={e => setForm({ ...form, student_id: e.target.value })}
          disabled={modal?.mode === 'edit'} placeholder="1091735" />
        <Field label="Full name" value={form.name}
          onChange={e => setForm({ ...form, name: e.target.value })} placeholder="Ali Al Dhaheri" />
        <Field label="Email" type="email" value={form.email || ''}
          onChange={e => setForm({ ...form, email: e.target.value })} placeholder="student@example.com" />
        <Field label="Course" value={form.course_id}
          onChange={e => setForm({ ...form, course_id: e.target.value })} />
      </Modal>

      <Modal open={!!confirm} onClose={() => setConfirm(null)} title="Remove student?"
        footer={<>
          <Button variant="ghost" onClick={() => setConfirm(null)}>Cancel</Button>
          <Button variant="danger" onClick={() => remove(confirm)}>Remove</Button>
        </>}>
        <p className="text-sm text-muted leading-relaxed">
          This removes <strong className="text-ink">{confirm?.name}</strong> from the roster and queues a
          command for the Pi to delete their stored face template. This cannot be undone.
        </p>
      </Modal>
    </div>
  )
}
