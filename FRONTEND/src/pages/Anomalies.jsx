import { useEffect, useState, useCallback } from 'react'
import { supabase, configured } from '../lib/supabase'
import { timeAgo } from '../lib/format'
import Badge from '../components/Badge'
import EmptyState from '../components/EmptyState'
import { ShieldAlert } from 'lucide-react'

const KIND_TONE = { piggyback: 'danger', impostor: 'danger', duplicate: 'warn', invalid_token: 'warn', multi_face: 'warn', unregistered: 'neutral' }
const DEMO = [
  { id: 1, kind: 'piggyback', message: 'Face of 1091735 presented Ayman\'s QR', created_at: new Date(Date.now()-200000).toISOString() },
  { id: 2, kind: 'impostor', message: 'Wrong face for Khalid Al Mazrouei cos=0.21', created_at: new Date(Date.now()-90000).toISOString() },
]

export default function Anomalies() {
  const [rows, setRows] = useState([])
  const load = useCallback(async () => {
    if (!configured) { setRows(DEMO); return }
    const { data } = await supabase.from('anomalies').select('*').order('created_at', { ascending: false }).limit(100)
    setRows(data || [])
  }, [])
  useEffect(() => {
    load()
    if (!configured) return
    const ch = supabase.channel('anoms-page')
      .on('postgres_changes', { event: 'INSERT', schema: 'public', table: 'anomalies' },
        p => setRows(r => [p.new, ...r]))
      .subscribe()
    return () => supabase.removeChannel(ch)
  }, [load])

  return (
    <div className="p-8 max-w-4xl">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold">Anomalies</h1>
        <p className="text-sm text-muted mt-0.5">Security events flagged by the scanner</p>
      </header>
      <div className="bg-panel hair">
        {rows.length === 0
          ? <EmptyState icon={ShieldAlert} title="No anomalies recorded" hint="Piggyback, impostor, duplicate and invalid-QR attempts appear here." />
          : rows.map(a => (
            <div key={a.id} className="hair-b last:border-0 px-5 py-3.5 flex items-center justify-between row-hover">
              <div className="flex items-center gap-3">
                <Badge tone={KIND_TONE[a.kind] || 'neutral'}>{a.kind}</Badge>
                <span className="text-sm text-muted">{a.message}</span>
              </div>
              <span className="text-xs text-faint tnum">{timeAgo(a.created_at)}</span>
            </div>
          ))}
      </div>
    </div>
  )
}
