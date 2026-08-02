import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "PolicyLens AI",
  description: "Grounded answers from your company policy documents.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}

