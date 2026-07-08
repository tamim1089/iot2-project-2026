import { useEffect, useState, useCallback } from 'react'
import { supabase, configured } from '../lib/supabase'
import { clockTime, timeAgo } from '../lib/format'
import StatCard from '../components/StatCard'
import Badge from '../components/Badge'
import EmptyState from '../components/EmptyState'
import { Activity, CheckCircle2, Clock, ShieldAlert, Radio } from 'lucide-react'

const DEMO_EVENTS = [
  { id: 1, student_name: 'Ali Al Dhaheri', student_id: '1091735', session_code: 'S1', status: 'OK', arrival_status: 'On Time', created_at: new Date(Date.now()-120000).toISOString() },
  { id: 2, student_name: 'Ayman Hanoun', student_id: '1094846', session_code: 'S1', status: 'OK', arrival_status: 'Late', created_at: new Date(Date.now()-60000).toISOString() },
  { id: 3, student_name: 'Abdulrahman Tameem', student_id: '1094004', session_code: 'S1', status: 'OK', arrival_status: 'On Time', created_at: new Date(Date.now()-30000).toISOString() },
]

export default function Dashboard() {
  const [events, setEvents] = useState([])
  const [anoms, setAnoms] = useState([])
  const [students, setStudents] = useState([])
  const [sessions, setSessions] = useState([])
  const [sel, setSel] = useState('all')
  const [live, setLive] = useState(false)

  const load = useCallback(async () => {
    if (!configured) { setEvents(DEMO_EVENTS); setStudents(new Array(6).fill(0)); setSessions([{ id: 1, session_code: 'S1' }]); return }
    const [{ data: ev }, { data: an }, { data: st }, { data: se }] = await Promise.all([
      supabase.from('attendance_events').select('*').order('created_at', { ascending: false }).limit(200),
      supabase.from('anomalies').select('*').order('created_at', { ascending: false }).limit(100),
      supabase.from('students').select('student_id'),
      supabase.from('sessions').select('*').order('class_date', { ascending: false }),
    ])
    setEvents(ev || []); setAnoms(an || []); setStudents(st || []); setSessions(se || [])
  }, [])

  useEffect(() => {
    load()
    if (!configured) return
    const ch = supabase.channel('dash')
      .on('postgres_changes', { event: 'INSERT', schema: 'public', table: 'attendance_events' },
        p => setEvents(e => [p.new, ...e].slice(0, 200)))
      .on('postgres_changes', { event: 'INSERT', schema: 'public', table: 'anomalies' },
        p => setAnoms(a => [p.new, ...a].slice(0, 100)))
      .subscribe(s => setLive(s === 'SUBSCRIBED'))
    return () => supabase.removeChannel(ch)
  }, [load])

  const inSel = code => sel === 'all' || !code || code === sel
  const fEvents = events.filter(e => sel === 'all' || e.session_code === sel)
  const fAnoms = anoms.filter(a => inSel(a.session_code))

  const present = new Set(fEvents.filter(e => e.status === 'OK').map(e => e.student_id)).size
  const late = fEvents.filter(e => e.status === 'OK' && e.arrival_status === 'Late').length
  const total = students.length || 0
  const rate = total ? Math.round((present / total) * 100) : 0
  const selLabel = sel === 'all' ? 'all sessions' : `session ${sel}`

  return (
    <div className="p-8 max-w-6xl">
      <header className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold">Dashboard</h1>
          <p className="text-sm text-muted mt-0.5">Live attendance overview</p>
        </div>
        <div className="flex items-center gap-3">
          <select
            value={sel}
            onChange={e => setSel(e.target.value)}
            className="bg-panel hair text-sm px-3 py-1.5 text-ink outline-none cursor-pointer"
            title="Filter by session"
          >
            <option value="all">All sessions</option>
            {sessions.map(s => (
              <option key={s.id ?? s.session_code} value={s.session_code}>
                {s.session_code}{s.class_date ? ` — ${s.class_date}` : ''}
              </option>
            ))}
          </select>
          <Badge tone={live ? 'ok' : 'neutral'}>
            <Radio size={12} className={live ? 'live-dot' : ''} /> {live ? 'Live' : (configured ? 'Connecting' : 'Demo data')}
          </Badge>
        </div>
      </header>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-8">
        <StatCard label="Present" value={present} accent sub={`of ${total || '—'} students`} />
        <StatCard label="Attendance" value={`${rate}%`} sub={selLabel} />
        <StatCard label="Late" value={late} sub="after 15-min window" />
        <StatCard label="Anomalies" value={fAnoms.length} sub="flagged events" />
      </div>

      <div className="grid lg:grid-cols-3 gap-3">
        <section className="lg:col-span-2 bg-panel hair">
          <div className="hair-b px-5 py-3 flex items-center gap-2">
            <Activity size={15} className="text-accent" />
            <h2 className="text-sm font-semibold">Live attendance feed</h2>
            {sel !== 'all' && <Badge tone="accent">{sel}</Badge>}
          </div>
          {fEvents.length === 0
            ? <EmptyState icon={Activity} title="No scans yet" hint={sel === 'all' ? 'Events appear here the moment the Pi marks a student.' : `No scans recorded for ${sel} yet.`} />
            : <ul>
                {fEvents.map(e => (
                  <li key={e.id} className="row-hover hair-b last:border-0 px-5 py-3 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      {e.status === 'OK'
                        ? <CheckCircle2 size={16} className="text-ok" />
                        : <ShieldAlert size={16} className="text-warn" />}
                      <div>
                        <div className="text-sm font-medium">{e.student_name || 'Unknown'}</div>
                        <div className="text-xs text-faint tnum">{e.student_id || '—'} · {e.session_code || '—'}</div>
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      {e.status === 'OK' && (
                        <Badge tone={e.arrival_status === 'Late' ? 'warn' : 'ok'}>
                          {e.arrival_status === 'Late' ? <Clock size={11} /> : null}
                          {e.arrival_status || 'On Time'}
                        </Badge>
                      )}
                      <span className="text-xs text-faint tnum w-14 text-right">{clockTime(e.created_at)}</span>
                    </div>
                  </li>
                ))}
              </ul>}
        </section>

        <section className="bg-panel hair">
          <div className="hair-b px-5 py-3 flex items-center gap-2">
            <ShieldAlert size={15} className="text-danger" />
            <h2 className="text-sm font-semibold">Recent anomalies</h2>
          </div>
          {fAnoms.length === 0
            ? <EmptyState icon={ShieldAlert} title="All clear" hint="Piggyback, impostor and duplicate attempts show up here." />
            : <ul>
                {fAnoms.map(a => (
                  <li key={a.id} className="hair-b last:border-0 px-5 py-3">
                    <div className="flex items-center justify-between mb-1">
                      <Badge tone="danger">{a.kind}</Badge>
                      <span className="text-xs text-faint tnum">{timeAgo(a.created_at)}</span>
                    </div>
                    <div className="text-xs text-muted leading-snug">{a.message}</div>
                  </li>
                ))}
              </ul>}
        </section>
      </div>
    </div>
  )
}
