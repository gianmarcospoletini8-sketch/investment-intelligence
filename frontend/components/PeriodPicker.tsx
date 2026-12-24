"use client";

// Scelta del periodo di un grafico (ADR 0136): pulsanti pronti oppure date "dal" / "al".
import { PERIODS, type Selection } from "@/lib/periods";

export const today = () => new Date().toISOString().slice(0, 10);

export default function PeriodPicker({
  sel,
  onChange,
  intraday = false,
  asOf,
  initial = "1a",
}: {
  sel: Selection;
  onChange: (s: Selection) => void;
  /** Mostra anche 1 giorno e 1 settimana. */
  intraday?: boolean;
  asOf?: string;
  /** Periodo a cui si torna togliendo le date. */
  initial?: string;
}) {
  const custom = "from" in sel ? sel : null;
  const max = asOf ?? today();
  const edit = (part: Partial<{ from: string; to: string }>) => {
    const next = { from: custom?.from ?? "", to: custom?.to ?? "", ...part };
    onChange(next.from || next.to ? next : { preset: initial });
  };
  return (
    <div className="actions" style={{ marginBottom: 10 }}>
      <span className="seg" role="group" aria-label="Periodo del grafico">
        {PERIODS.filter((p) => intraday || p.months > 0).map((p) => {
          const on = "preset" in sel && sel.preset === p.id;
          const blocked = p.id === "1g" && !!asOf;
          return (
            <button
              key={p.id}
              aria-pressed={on}
              disabled={blocked}
              title={blocked ? "Non disponibile nella vista storica: i prezzi dentro la giornata non si salvano" : p.title}
              onClick={() => onChange({ preset: p.id })}
            >
              {p.label}
            </button>
          );
        })}
      </span>
      <label className="small">
        dal <input type="date" value={custom?.from ?? ""} max={max} onChange={(e) => edit({ from: e.target.value })} />
      </label>
      <label className="small">
        al <input type="date" value={custom?.to ?? ""} max={max} onChange={(e) => edit({ to: e.target.value })} />
      </label>
      {custom ? (
        <button className="link" onClick={() => onChange({ preset: initial })}>
          Togli le date
        </button>
      ) : null}
    </div>
  );
}

export const REVERSED = 'La data "dal" viene dopo la data "al": correggi una delle due.';
