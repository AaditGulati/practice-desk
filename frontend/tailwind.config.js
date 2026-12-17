/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#F7F6F3',
        surface: '#FFFFFF',
        ink: '#111111',
        muted: '#787774',
        line: '#EAEAEA',
        pale: {
          red: { bg: '#FDEBEC', text: '#9F2F2D' },
          blue: { bg: '#E1F3FE', text: '#1F6C9F' },
          green: { bg: '#EDF3EC', text: '#346538' },
          yellow: { bg: '#FBF3DB', text: '#956400' },
        },
      },
      fontFamily: {
        sans: ['"DM Sans"', 'system-ui', 'sans-serif'],
        serif: ['Fraunces', 'Newsreader', 'Georgia', 'serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      borderRadius: {
        btn: '5px',
        panel: '8px',
      },
      boxShadow: {
        soft: '0 2px 8px rgba(0,0,0,0.04)',
      },
      transitionTimingFunction: {
        enter: 'cubic-bezier(0.16, 1, 0.3, 1)',
      },
      keyframes: {
        fadeUp: {
          '0%': { opacity: '0', transform: 'translateY(12px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
      animation: {
        fadeUp: 'fadeUp 600ms cubic-bezier(0.16, 1, 0.3, 1) both',
      },
    },
  },
  plugins: [],
}
