"use client";

import { useCallback, useEffect, useState } from "react";
import { NATURE } from "@/lib/format";

export function NatureBadge({ nature }: { nature: string }) {
  const n = NATURE[nature] ?? { label: nature, tone: "interpretazione", help: "" };
  return (
    <span className={`badge ${n.tone}`} title={n.help}>
      {n.label}
    </span>
  );
}

export function CategoryBadge({ category }: { category: string }) {
  return <span className={`badge ${category}`}>{category}</span>;
}

export function ErrorNote({ error }: { error: string | null }) {
  if (!error) return null;
  return <div className="notice error">{error}</div>;
}

export function Warnings({ items, title = "Avvisi del calcolo" }: { items: string[]; title?: string }) {
  if (!items.length) return null;
  return (
    <div className="notice">
      <strong>{title}</strong>
      <ul className="plain small">
        {items.map((w, i) => (
          <li key={i}>{w}</li>
        ))}
      </ul>
    </div>
  );
}

export function Tile({ k, v, sub }: { k: string; v: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="tile">
      <div className="k">{k}</div>
      <div className="v">{v}</div>
      {sub ? <div className="small muted">{sub}</div> : null}
    </div>
  );
}

/** Carica dati all'apertura della pagina e su richiesta (reload). */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(load, deps);
  const reload = useCallback(() => {
    setLoading(true);
    run()
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [run]);
  useEffect(reload, [reload]);
  return { data, error, loading, reload, setData };
}
