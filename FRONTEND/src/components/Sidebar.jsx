import { NavLink, useNavigate } from 'react-router-dom'
import { LayoutDashboard, Users, CalendarDays, ShieldAlert, LogOut, ScanFace } from 'lucide-react'
import { supabase } from '../lib/supabase'

const nav = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/students', label: 'Students', icon: Users },
  { to: '/sessions', label: 'Sessions', icon: CalendarDays },
  { to: '/anomalies', label: 'Anomalies', icon: ShieldAlert },
]

export default function Sidebar({ email }) {
  const navigate = useNavigate()
  async function signOut() {
    if (supabase) await supabase.auth.signOut()
    navigate('/login')
  }
  return (
    <aside className="w-60 shrink-0 hair-r bg-panel flex flex-col">
      <div className="px-5 py-5 hair-b">
        <div className="flex items-center gap-2 text-accent">
          <ScanFace size={20} strokeWidth={1.6} />
          <span className="font-semibold tracking-tight">CEN425</span>
        </div>
        <div className="text-xs text-faint mt-1">Attendance Console</div>
      </div>
      <nav className="flex-1 py-3">
        {nav.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end}
            className={({ isActive }) =>
              `flex items-center gap-3 px-5 py-2.5 text-sm border-l-2 transition-colors ${
                isActive ? 'border-accent text-accent bg-accent/5 font-medium'
                         : 'border-transparent text-muted hover:text-ink hover:bg-ink/[0.03]'}`}>
            <Icon size={17} strokeWidth={1.7} />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="hair-b border-b-0 border-t border-line px-5 py-4">
        <div className="text-xs text-faint truncate mb-2">{email || 'teacher'}</div>
        <button onClick={signOut}
          className="flex items-center gap-2 text-sm text-muted hover:text-danger transition-colors">
          <LogOut size={15} /> Sign out
        </button>
      </div>
    </aside>
  )
}
