import { useState } from 'react'
import { supabase } from '../lib/supabase'
import { ScanFace } from 'lucide-react'

export default function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setBusy(true); setErr('')
    const { error } = await supabase.auth.signInWithPassword({ email, password })
    if (error) setErr(error.message)
    setBusy(false)
  }

  return (
    <div className="h-full grid place-items-center bg-paper px-4">
      <div className="w-full max-w-sm">
        <div className="flex items-center gap-2 text-accent mb-1">
          <ScanFace size={22} strokeWidth={1.6} />
          <span className="font-semibold text-lg tracking-tight">CEN425</span>
        </div>
        <h1 className="text-2xl font-semibold mb-1">Attendance Console</h1>
        <p className="text-sm text-muted mb-8">Instructor sign-in.</p>

        <form onSubmit={submit} className="bg-panel hair p-6">
          <label className="block mb-4">
            <span className="block text-xs uppercase tracking-wider text-faint mb-1.5">Email</span>
            <input type="email" required value={email} onChange={e => setEmail(e.target.value)}
              className="w-full bg-paper hair px-3 py-2 text-base focus:border-accent focus:bg-panel" />
          </label>
          <label className="block mb-5">
            <span className="block text-xs uppercase tracking-wider text-faint mb-1.5">Password</span>
            <input type="password" required value={password} onChange={e => setPassword(e.target.value)}
              className="w-full bg-paper hair px-3 py-2 text-base focus:border-accent focus:bg-panel" />
          </label>
          {err && <div className="text-sm text-danger mb-4">{err}</div>}
          <button disabled={busy}
            className="w-full bg-accent text-paper py-2.5 text-sm font-medium hover:bg-accent-soft disabled:opacity-40">
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
        <p className="text-xs text-faint mt-4 leading-relaxed">
          Create the instructor account once in Supabase → Authentication → Users.
        </p>
      </div>
    </div>
  )
}
