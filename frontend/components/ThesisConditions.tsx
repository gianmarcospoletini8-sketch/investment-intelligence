"use client";

import { useState } from "react";
import { ErrorNote } from "@/components/bits";
import type { ThesisCondition, ThesisMetrics, ThesisResult } from "@/lib/api";
import { api } from "@/lib/api";
import { parseNumber } from "@/lib/operational";

/** Riga in modifica: la soglia resta testo finche' non si salva. */
interface Row {
  metric: string;
  op: "min" | "max";
  text: string;
}

const STATUS: Record<ThesisResult["status"], { mark: string; label: string; color: string }> = {
  regge: { mark: "✓", label: "regge", color: "#2e7d32" },
  rotta: { mark: "✗", label: "rotta", color: "#c62828" },
  non_misurabile: { mark: "?", label: "nessun dato oggi", color: "#8a8a8a" },
};

export function conditionsFromRows(rows: Row[], metrics: ThesisMetrics): ThesisCondition[] {
  const out: ThesisCondition[] = [];
  for (const r of rows) {
    const x = parseNumber(r.text);
    if (x === null) throw new Error(`soglia mancante o non valida per "${metrics[r.metric]?.etichetta ?? r.metric}"`);
    out.push({ metric: r.metric, op: r.op, threshold: metrics[r.metric]?.percentuale ? x / 100 : x });
  }
  return out;
}

function rowsFrom(conds: ThesisResult[], metrics: ThesisMetrics): Row[] {
  return conds.map((c) => ({
    metric: c.metric,
    op: c.op as "min" | "max",
    text: String(metrics[c.metric]?.percentuale ? +(c.threshold * 100).toFixed(4) : c.threshold),
  }));
}

/** Righe di condizioni misurabili: metrica, almeno/al massimo, soglia. */
export function ConditionsEditor({
  metrics,
  rows,
  setRows,
}: {
  metrics: ThesisMetrics;
  rows: Row[];
  setRows: (r: Row[]) => void;
}) {
  const keys = Object.keys(metrics);
  const update = (i: number, patch: Partial<Row>) => setRows(rows.map((r, k) => (k === i ? { ...r, ...patch } : r)));
  return (
    <div>
      {rows.map((r, i) => (
        <div className="actions" key={i}>
          <select value={r.metric} onChange={(e) => update(i, { metric: e.target.value })}>
            {keys.map((k) => (
              <option key={k} value={k}>
                {metrics[k].etichetta}
              </option>
            ))}
          </select>
          <select value={r.op} onChange={(e) => update(i, { op: e.target.value as "min" | "max" })}>
            <option value="min">almeno</option>
            <option value="max">al massimo</option>
          </select>
          <input className="num" value={r.text} onChange={(e) => update(i, { text: e.target.value })} />
          <span className="small muted">{metrics[r.metric]?.percentuale ? "%" : ""}</span>
          <button className="link" onClick={() => setRows(rows.filter((_, k) => k !== i))}>
            togli
          </button>
        </div>
      ))}
      {rows.length < 8 && keys.length ? (
        <button className="link" onClick={() => setRows([...rows, { metric: keys[0], op: "min", text: "" }])}>
          + aggiungi una condizione misurabile
        </button>
      ) : null}
    </div>
  );
}

export function useConditionRows(): [Row[], (r: Row[]) => void] {
  const [rows, setRows] = useState<Row[]>([]);
  return [rows, setRows];
}

/** Condizioni della tesi di una decisione, con lo stato di oggi e la correzione. */
export function ConditionsStatus({
  id,
  conds,
  metrics,
  onChange,
}: {
  id: number;
  conds: ThesisResult[];
  metrics: ThesisMetrics;
  onChange: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [rows, setRows] = useState<Row[]>([]);
  const [error, setError] = useState<string | null>(null);
  const save = async () => {
    setError(null);
    try {
      const condizioni = conditionsFromRows(rows, metrics);
      await api.journalCorrection(id, { nota: "condizioni della tesi cambiate", condizioni });
      setEditing(false);
      onChange();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <div className="small" style={{ margin: "6px 0" }}>
      {conds.length ? (
        <ul style={{ margin: "4px 0", paddingLeft: 18 }}>
          {conds.map((c, i) => {
            const s = STATUS[c.status];
            const val =
              c.value === null ? "n.d." : metrics[c.metric]?.percentuale ? `${(c.value * 100).toFixed(1)}%` : c.value.toFixed(2);
            return (
              <li key={i}>
                <span style={{ color: s.color, fontWeight: 600 }}>
                  {s.mark} {s.label}
                </span>
                : {c.text} (oggi {val})
              </li>
            );
          })}
        </ul>
      ) : null}
      {editing ? (
        <>
          <ConditionsEditor metrics={metrics} rows={rows} setRows={setRows} />
          <button className="link" onClick={save}>
            salva come correzione
          </button>{" "}
          <button className="link" onClick={() => setEditing(false)}>
            annulla
          </button>
          <ErrorNote error={error} />
        </>
      ) : (
        <button
          className="link"
          onClick={() => {
            setRows(rowsFrom(conds, metrics));
            setEditing(true);
          }}
        >
          {conds.length ? "cambia le condizioni misurabili" : "aggiungi condizioni misurabili"}
        </button>
      )}
    </div>
  );
}
