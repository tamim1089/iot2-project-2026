export default function Field({ label, ...props }) {
  return (
    <label className="block mb-4">
      <span className="block text-xs uppercase tracking-wider text-faint mb-1.5">{label}</span>
      <input
        {...props}
        className="w-full bg-paper hair px-3 py-2 text-base text-ink placeholder:text-faint
                   focus:border-accent focus:bg-panel transition-colors"
      />
    </label>
  )
}
