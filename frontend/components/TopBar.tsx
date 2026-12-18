"use client";

import Link from "next/link";
import Didactic from "@/components/Didactic";
import ExportButtons from "@/components/ExportButtons";
import QuickSearch from "@/components/QuickSearch";
import { useLang, useTr } from "@/components/LangProvider";
import { NAV } from "@/lib/i18n";

/** Intestazione di ogni pagina: marchio, ricerca rapida, menu e scelta della lingua. */
export function TopBar() {
  const { lang, setLang } = useLang();
  const tr = useTr();
  return (
    <header className="top">
      <Link href="/" className="brand">
        Investment Intelligence
      </Link>
      <QuickSearch />
      <nav>
        {NAV.map(([href, it, en]) => (
          <Link key={href} href={href}>
            {tr(it, en)}
          </Link>
        ))}
      </nav>
      <ExportButtons />
      <Didactic />
      <button
        className="link small"
        title={tr("Switch to English", "Passa all'italiano")}
        onClick={() => setLang(lang === "en" ? "it" : "en")}
      >
        {lang === "en" ? "IT" : "EN"}
      </button>
    </header>
  );
}

export function Disclaimer() {
  const tr = useTr();
  return (
    <p className="disclaimer">
      {tr(
        "Strumento di ricerca e supporto alle decisioni. Non costituisce consulenza finanziaria e non garantisce rendimenti. Ogni numero mostra la sua natura (dato ufficiale o osservato, calcolo, ipotesi) e la sua fonte.",
        "Research and decision-support tool. It is not financial advice and does not guarantee returns. Every number shows its nature (official or observed data, calculation, assumption) and its source.",
      )}
    </p>
  );
}
