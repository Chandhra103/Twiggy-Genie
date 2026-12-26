import type { Metadata, Viewport } from "next";
import "@fontsource-variable/inter";
import PwaRegister from "./pwa-register";
import "./globals.css";

export const metadata: Metadata = {
  title: "Twiggy Genie — order food from any AI assistant",
  description:
    "Type what you're craving and Genie searches restaurants, builds your cart, previews it, and orders only after your confirmation. Also works over MCP in Claude, ChatGPT, Gemini and Cursor.",
  applicationName: "Twiggy Genie",
  keywords: ["food delivery", "AI order", "MCP", "restaurants", "Genie"],
  authors: [{ name: "Twiggy Genie" }],
  icons: {
    icon: "/icon.svg",
    apple: "/icon-192.png",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ea580c" },
    { media: "(prefers-color-scheme: dark)", color: "#431407" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        {children}
        <PwaRegister />
      </body>
    </html>
  );
}
