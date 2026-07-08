export default function StatCard({ label, value, sub, accent }) {
  return (
    <div className="bg-panel hair p-5 flex flex-col gap-2">
      <div className="text-xs uppercase tracking-wider text-faint">{label}</div>
      <div className={`tnum text-3xl ${accent ? 'text-accent' : 'text-ink'}`}>{value}</div>
      {sub && <div className="text-xs text-muted">{sub}</div>}
    </div>
  )
}
