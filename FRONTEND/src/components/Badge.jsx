const styles = {
  ok:      'text-ok border-ok/30 bg-ok/5',
  warn:    'text-warn border-warn/30 bg-warn/5',
  danger:  'text-danger border-danger/30 bg-danger/5',
  neutral: 'text-muted border-line-strong bg-transparent',
  accent:  'text-accent border-accent/30 bg-accent/5',
}
export default function Badge({ tone = 'neutral', children }) {
  return (
    <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 text-xs font-medium border ${styles[tone]}`}>
      {children}
    </span>
  )
}
