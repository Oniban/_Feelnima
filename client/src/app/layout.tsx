import type { Metadata } from "next";
import { Inter, Playfair_Display } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const playfair = Playfair_Display({
  subsets: ["latin"],
  variable: "--font-playfair",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Feelnima — Feel-Tuned Film Discovery",
  description: "Feelnima reads your vibe and finds films shaped around how you want to feel next.",
  icons: {
    icon: "/icon.png",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning className={`${inter.variable} ${playfair.variable} dark`}>
      <body suppressHydrationWarning className="bg-[#07090e] text-slate-100 antialiased min-h-screen selection:bg-purple-500/30 selection:text-purple-200">
        {children}
      </body>
    </html>
  );
}
