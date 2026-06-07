import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
});

export const metadata: Metadata = {
  title: {
    default: "Lipia Online — M-Pesa Payment Gateway",
    template: "%s | Lipia Online",
  },
  description:
    "Simplify M-Pesa payments with Lipia Online. Accept payments via STK Push, payment links, and developer API powered by Safaricom Daraja.",
  keywords: [
    "M-Pesa",
    "payment gateway",
    "Daraja API",
    "STK Push",
    "Kenya payments",
    "Lipia Online",
  ],
  openGraph: {
    title: "Lipia Online",
    description: "Simplifying the Safaricom Daraja API",
    type: "website",
    locale: "en_US",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col bg-white text-zinc-900 font-sans">
        {children}
      </body>
    </html>
  );
}
