/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        slatebg: '#090d16',
        panel: '#111827',
        borderdark: '#1f2937',
      },
    },
  },
  plugins: [],
}
