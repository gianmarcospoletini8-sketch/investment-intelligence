import type { Metadata } from "next";
import "./globals.css";
import { LangProvider } from "@/components/LangProvider";
import { Disclaimer, TopBar } from "@/components/TopBar";

export const metadata: Metadata = {
  title: "Investment Intelligence",
  description: "Piattaforma personale di ricerca sugli investimenti",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="it">
      <body>
        <LangProvider>
          <TopBar />
          <main>
            {children}
            <Disclaimer />
          </main>
        </LangProvider>
      </body>
    </html>
  );
}
