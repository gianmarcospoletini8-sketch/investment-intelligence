import type { Metadata } from "next";
import Link from "next/link";
import QuickSearch from "@/components/QuickSearch";
import "./globals.css";

export const metadata: Metadata = {
  title: "Investment Intelligence",
  description: "Piattaforma personale di ricerca sugli investimenti",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="it">
      <body>
        <header className="top">
          <Link href="/" className="brand">
            Investment Intelligence
          </Link>
          <QuickSearch />
          <nav>
            <Link href="/inizia">Inizia qui</Link>
            <Link href="/oggi">Oggi</Link>
            <Link href="/arena">Arena</Link>
            <Link href="/">Titoli</Link>
            <Link href="/decisioni">Decisioni</Link>
            <Link href="/confronto">Confronto</Link>
            <Link href="/operativa">Operativa</Link>
            <Link href="/notizie">Notizie</Link>
            <Link href="/report">Report</Link>
            <Link href="/diario">Diario</Link>
            <Link href="/simulato">Simulato</Link>
            <Link href="/obiettivi">PAC e obiettivi</Link>
            <Link href="/regimi">Regimi</Link>
            <Link href="/sensibilita">Sensibilità</Link>
            <Link href="/scenario">Scenari</Link>
            <Link href="/fiscale">Fiscale</Link>
            <Link href="/fine-anno">Fine anno</Link>
            <Link href="/ucits">ETF europei</Link>
            <Link href="/taratura">Taratura</Link>
            <Link href="/prova-modelli">Prova AI</Link>
            <Link href="/consumo-ai">Consumo AI</Link>
            <Link href="/screener">Screener</Link>
            <Link href="/portafogli">Portafogli</Link>
            <Link href="/backtest">Backtest</Link>
            <Link href="/calcoli">Storico calcoli</Link>
            <Link href="/quarantena">Quarantena</Link>
          </nav>
        </header>
        <main>
          {children}
          <p className="disclaimer">
            Strumento di ricerca e supporto alle decisioni. Non costituisce consulenza finanziaria e non
            garantisce rendimenti. Ogni numero mostra la sua natura (dato ufficiale o osservato, calcolo,
            ipotesi) e la sua fonte.
          </p>
        </main>
      </body>
    </html>
  );
}
