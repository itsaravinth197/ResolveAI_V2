/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"], mono: ['"IBM Plex Mono"', "ui-monospace", "monospace"] },
      colors: {
        navy: { 950: "#07142A", 900: "#0B1B33", 800: "#12294A", 700: "#1B3A66", 600: "#2B4E82" },
        ink: "#0F172A", line: "#E3E8EF", surface: "#F6F8FB",
        brand: { DEFAULT: "#2563EB", dark: "#1D4ED8", soft: "#EAF1FE" },
      },
    },
  },
  plugins: [],
};
