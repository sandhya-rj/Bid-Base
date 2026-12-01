import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bb-canvas)",
        surface: "var(--bb-surface)",
        "surface-subtle": "var(--bb-surface-subtle)",
        sidebar: "var(--bb-sidebar-bg)",
        "ink-primary": "var(--bb-text-primary)",
        "ink-secondary": "var(--bb-text-secondary)",
        "ink-muted": "var(--bb-text-muted)",
        "border-default": "var(--bb-border-default)",
        "border-subtle": "var(--bb-border-subtle)",
        "action-primary": "var(--bb-primary-btn-bg)",
        "action-green": "var(--bb-action-green-bg)",
        "accent-orange": "var(--bb-accent-orange)",
      },
      fontFamily: {
        sans: ["var(--font-poppins)", "var(--font-inter)", "ui-sans-serif", "system-ui", "sans-serif"],
        serif: ["var(--font-playfair)", "Georgia", "serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Monaco", "Consolas", "monospace"],
      },
      borderRadius: {
        card: "2px",
        btn: "2px",
        badge: "2px",
      },
      boxShadow: {
        card: "0 1px 2px 0 rgba(28, 25, 23, 0.04)",
        "card-hover": "0 10px 25px -5px rgba(28, 25, 23, 0.08), 0 4px 10px -6px rgba(28, 25, 23, 0.04)",
        modal: "0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 8px 10px -6px rgba(0, 0, 0, 0.1)",
      },
    },
  },
  plugins: [],
};

export default config;
