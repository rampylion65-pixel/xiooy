import type { Config } from "tailwindcss";
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: { extend: { colors: { ink: "#0b0b0d", gold: "#e8c47a" }, fontFamily: { serif: ["Instrument Serif", "Georgia", "serif"], mono: ["JetBrains Mono", "monospace"] } } },
  plugins: []
} satisfies Config;
