import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  darkMode: "class",
  theme: {
    container: {
      center: true,
      padding: "1.5rem",
    },
    extend: {
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
      },
      colors: {
        background: "#0B1220",
        surface: "#131A2B",
        "surface-hover": "#172040",
        line: "#1E2A44",
        "text-primary": "#E6ECF5",
        "text-secondary": "#8A95AD",
        "text-tertiary": "#5C6783",
        accent: {
          DEFAULT: "#F5A524",
          dim: "#7A5212",
        },
        band: {
          1: "#F5F7FA",
          2: "#FCE96A",
          3: "#F5A524",
          4: "#E8590C",
          5: "#C92A2A",
        },
      },
      borderRadius: {
        xl: "0.875rem",
        lg: "0.625rem",
      },
      fontSize: {
        kpi: ["2.25rem", { lineHeight: "2.5rem", letterSpacing: "-0.02em", fontWeight: "600" }],
      },
      keyframes: {
        "accordion-down": { from: { height: "0" }, to: { height: "var(--radix-accordion-content-height)" } },
        "accordion-up":   { from: { height: "var(--radix-accordion-content-height)" }, to: { height: "0" } },
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};

export default config;
