import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Bid Base — Governed Procurement Intelligence",
  description: "Supplier-side governed agentic procurement intelligence platform.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="bg-white text-slate-900 antialiased">{children}</body>
    </html>
  );
}
