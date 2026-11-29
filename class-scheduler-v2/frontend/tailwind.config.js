/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', '"Noto Sans Ethiopic"', 'sans-serif'],
        timetable: ['"Barlow Semi Condensed"', '"Noto Sans Ethiopic"', 'sans-serif'],
        serif: ['"Source Serif 4"', '"Noto Sans Ethiopic"', 'serif'],
      },
    },
  },
  plugins: [],
};
