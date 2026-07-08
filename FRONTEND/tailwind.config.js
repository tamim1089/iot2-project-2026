/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        paper:  '#FAFAF7',
        panel:  '#FFFFFF',
        ink:    '#1C1917',
        muted:  '#6B6660',
        faint:  '#9A938B',
        accent: '#2A4858',
        'accent-soft': '#3B5E72',
        line:   'rgba(28,25,23,0.08)',
        'line-strong': 'rgba(28,25,23,0.14)',
        ok:     '#3F6E4B',
        warn:   '#9A6B2F',
        danger: '#9B3B3B',
      },
      fontFamily: {
        sans: ['"IBM Plex Sans"', 'system-ui', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'monospace'],
      },
      borderRadius: { none: '0', sm: '3px', DEFAULT: '4px', md: '5px' },
      fontSize: {
        xs: ['12px', { lineHeight: '16px', letterSpacing: '0.02em' }],
        sm: ['13px', { lineHeight: '18px' }],
        base: ['14px', { lineHeight: '20px' }],
        lg: ['16px', { lineHeight: '22px' }],
        xl: ['20px', { lineHeight: '26px', letterSpacing: '-0.01em' }],
        '2xl': ['28px', { lineHeight: '32px', letterSpacing: '-0.02em' }],
        '3xl': ['40px', { lineHeight: '44px', letterSpacing: '-0.03em' }],
      },
    },
  },
  plugins: [],
}
