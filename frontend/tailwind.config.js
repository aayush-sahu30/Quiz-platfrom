/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#17202E",
        mist: "#EEF1F5",
        line: "#D5DBE4",
        muted: "#5B6678",
        accent: "#2F54EB",
        good: "#0F7B4F",
        bad: "#B42318",
      },
      fontFamily: {
        sans: ["system-ui", "-apple-system", "Segoe UI", "Roboto", "Noto Sans", "sans-serif"],
      },
    },
  },
  plugins: [],
};
