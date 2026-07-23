/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          50: '#f6f8f9', 100: '#e9eef1', 200: '#cfdae1', 300: '#a7bcc8',
          400: '#7799aa', 500: '#567c90', 600: '#446478', 700: '#3a5263',
          800: '#334654', 900: '#1d2c37', 950: '#111c24',
        },
        signal: {
          act: '#b42318', reach: '#b54708', confirm: '#175cd3', routine: '#067647',
        },
      },
      fontFamily: {
        sans: ['system-ui', '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(16,24,40,.06), 0 1px 3px rgba(16,24,40,.10)',
      },
    },
  },
  plugins: [],
}
