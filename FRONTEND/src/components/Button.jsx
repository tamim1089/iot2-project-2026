const variants = {
  primary: 'bg-accent text-paper hover:bg-accent-soft border-accent',
  ghost:   'bg-transparent text-ink hover:bg-ink/5 border-line-strong',
  danger:  'bg-transparent text-danger hover:bg-danger/5 border-danger/40',
}
export default function Button({ variant = 'primary', className = '', ...props }) {
  return (
    <button
      {...props}
      className={`px-3.5 py-2 text-sm font-medium border transition-colors
                  disabled:opacity-40 disabled:cursor-not-allowed ${variants[variant]} ${className}`}
    />
  )
}
