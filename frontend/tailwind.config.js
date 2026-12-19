/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        app: "var(--c-app)", surface: "var(--c-surface)", subtle: "var(--c-subtle)", line: "var(--c-line)",
        ink: "var(--c-ink)", ink2: "var(--c-ink2)", muted: "var(--c-muted)",
        brand: { DEFAULT: "var(--c-brand)", hover: "var(--c-brand-hover)", soft: "var(--c-brand-soft)" },
        obs: "var(--c-obs)", pos: "var(--c-pos)", neg: "var(--c-neg)", unk: "var(--c-unk)",
        hpos: "var(--c-hpos)", hneg: "var(--c-hneg)", warn: "var(--c-warn)", warnbg: "var(--c-warnbg)", critbg: "var(--c-critbg)",
      },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
                    mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"] },
      borderRadius: { card: "8px" },
    },
  },
  plugins: [],
};
