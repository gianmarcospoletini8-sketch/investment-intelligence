"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useTr } from "@/components/LangProvider";
import { api, type SearchHit } from "@/lib/api";

/** Ricerca rapida per nome, ticker o ISIN da ogni pagina (ADR 0096). Tasto "/" per iniziare. */
export default function QuickSearch() {
  const router = useRouter();
  const tr = useTr();
  const KIND: Record<string, string> = {
    titolo: tr("titolo", "stock"),
    etf: "ETF",
    indice: tr("indice", "index"),
  };
  const box = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable);
      if (e.key === "/" && !typing) {
        e.preventDefault();
        box.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    const t = text.trim();
    if (!t) {
      setHits([]);
      setError(null);
      return;
    }
    let stale = false;
    const timer = setTimeout(() => {
      api
        .search(t)
        .then((r) => {
          if (stale) return;
          setHits(r.risultati);
          setActive(0);
          setError(null);
        })
        .catch((e: unknown) => {
          if (!stale) setError(e instanceof Error ? e.message : String(e));
        });
    }, 200);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [text]);

  const go = (hit: SearchHit | undefined) => {
    if (!hit) return;
    setOpen(false);
    setText("");
    box.current?.blur();
    router.push(`/titolo/${encodeURIComponent(hit.id)}`);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => Math.min(a + 1, hits.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      go(hits[active]);
    } else if (e.key === "Escape") {
      setOpen(false);
      box.current?.blur();
    }
  };

  const show = open && text.trim() !== "";
  return (
    <div className="quick-search">
      <input
        ref={box}
        type="search"
        value={text}
        placeholder={tr(
          "Cerca nome, ticker o ISIN ( / )",
          "Search name, ticker or ISIN ( / )",
        )}
        aria-label={tr("Ricerca rapida", "Quick search")}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={onKeyDown}
      />
      {show && (
        <ul className="quick-search-list" role="listbox">
          {error && (
            <li className="muted small">
              {tr("Ricerca non riuscita", "Search failed")}: {error}
            </li>
          )}
          {!error && hits.length === 0 && (
            <li className="muted small">
              {tr("Nessuno strumento trovato.", "No instrument found.")}
            </li>
          )}
          {hits.map((h, i) => (
            <li
              key={h.id}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : undefined}
              onMouseEnter={() => setActive(i)}
              onMouseDown={(e) => {
                e.preventDefault();
                go(h);
              }}
            >
              <strong>{h.id}</strong> {h.nome ?? ""}
              <span className="muted small">
                {" "}
                · {KIND[h.tipo] ?? h.tipo}
                {h.in_watchlist ? " · watchlist" : ""}
                {h.dati_al
                  ? ""
                  : tr(
                      " · prezzi non ancora scaricati",
                      " · prices not downloaded yet",
                    )}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
