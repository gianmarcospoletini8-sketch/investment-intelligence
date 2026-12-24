import type { Metadata } from "next";
import "@fontsource-variable/inter/wght.css";
import "@fontsource-variable/schibsted-grotesk/wght.css";
import "./globals.css";
import { LangProvider } from "@/components/LangProvider";
import { SideNav } from "@/components/SideNav";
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
          <div className="shell">
            <SideNav />
            <div className="page">
              <TopBar />
              <main>
                {children}
                <Disclaimer />
              </main>
            </div>
          </div>
        </LangProvider>
      </body>
    </html>
  );
}
