"use client";

// Scelta del periodo di un grafico (ADR 0136): pulsanti pronti oppure date "dal" / "al".
import { useTr } from "@/components/LangProvider";
import { PERIODS, type Selection } from "@/lib/periods";

export const today = () => new Date().toISOString().slice(0, 10);

export default function PeriodPicker({
  sel,
  onChange,
  options = PERIODS,
  asOf,
  initial = "1a",
}: {
  sel: Selection;
  onChange: (s: Selection) => void;
  /** Periodi da mostrare. */
  options?: typeof PERIODS;
  asOf?: string;
  /** Periodo a cui si torna togliendo le date. */
  initial?: string;
}) {
  const tr = useTr();
  const custom = "from" in sel ? sel : null;
  const max = asOf ?? today();
  const edit = (part: Partial<{ from: string; to: string }>) => {
    const next = { from: custom?.from ?? "", to: custom?.to ?? "", ...part };
    onChange(next.from || next.to ? next : { preset: initial });
  };
  return (
    <div className="actions" style={{ marginBottom: 10 }}>
      <span className="seg" role="group" aria-label={tr("Periodo del grafico", "Chart period")}>
        {options.map((p) => {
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
        {tr("dal", "from")}{" "}
        <input type="date" value={custom?.from ?? ""} max={max} onChange={(e) => edit({ from: e.target.value })} />
      </label>
      <label className="small">
        {tr("al", "to")}{" "}
        <input type="date" value={custom?.to ?? ""} max={max} onChange={(e) => edit({ to: e.target.value })} />
      </label>
      {custom ? (
        <button className="link" onClick={() => onChange({ preset: initial })}>
          {tr("Togli le date", "Clear dates")}
        </button>
      ) : null}
    </div>
  );
}

export function Reversed() {
  const tr = useTr();
  return (
    <div className="notice">
      {tr(
        'La data "dal" viene dopo la data "al": correggi una delle due.',
        'The "from" date is after the "to" date: fix one of the two.',
      )}
    </div>
  );
}
