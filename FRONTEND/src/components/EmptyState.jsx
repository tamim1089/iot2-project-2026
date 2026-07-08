export default function EmptyState({ icon: Icon, title, hint }) {
  return (
    <div className="flex flex-col items-center justify-center py-16 text-center">
      {Icon && <Icon size={28} strokeWidth={1.4} className="text-faint mb-3" />}
      <div className="text-sm font-medium text-muted">{title}</div>
      {hint && <div className="text-xs text-faint mt-1 max-w-xs">{hint}</div>}
    </div>
  )
}
