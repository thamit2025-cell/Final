import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MicroFlex Commerce Platform",
  description:
    "Membership-first retail, customer portal, admin operations, loyalty, and phased BNPL commerce platform.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="antialiased">{children}</body>
    </html>
  );
}
