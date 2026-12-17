"use client";

import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

const LEVEL: Record<string, { text: string; color: string }> = {
  alta: { text: "alta: si vende in meno di un giorno", color: "#2e7d32" },
  media: { text: "media: servono alcuni giorni o lo spread pesa", color: "#e65100" },
  bassa: { text: "bassa: oltre 5 giorni per uscire", color: "#c62828" },
  non_misurabile: { text: "non misurabile", color: "#555" },
};

function money(x: number | null | undefined): string {
  if (x == null) return "-";
  if (x >= 1e9) return `${num(x / 1e9, 1)} mld €`;
  if (x >= 1e6) return `${num(x / 1e6, 1)} mln €`;
  return `${num(x, 0)} €`;
}

/** Liquidita' del titolo (ADR 0061): giorni per vendere la posizione e spread stimato. */
export default function LiquidityView({ id, asOf }: { id: string; asOf?: string }) {
  const [amount, setAmount] = useState<number | undefined>(undefined);
  const [draft, setDraft] = useState("");
  const d = useLoad(() => api.liquidity(id, amount, asOf), [id, amount, asOf]);
  const lv = d.data ? LEVEL[d.data.level] : null;
  return (
    <div>
      <ErrorNote error={d.error} />
      {d.data && lv ? (
        <>
          <p>
            Liquidità <strong style={{ color: lv.color }}>{lv.text}</strong>.
          </p>
          <table>
            <tbody>
              <tr>
                <td>Scambiato in media al giorno (mediana, {d.data.sessions} sedute)</td>
                <td>{money(d.data.adv_eur)}</td>
              </tr>
              <tr>
                <td>Posizione considerata ({d.data.origine_posizione})</td>
                <td>{money(d.data.position_eur)}</td>
              </tr>
              <tr>
                <td>Giorni per vendere al {pct(d.data.partecipazione, 0)} del volume giornaliero</td>
                <td>{d.data.days_to_sell == null ? "-" : num(d.data.days_to_sell, d.data.days_to_sell < 1 ? 2 : 1)}</td>
              </tr>
              <tr>
                <td>Spread stimato</td>
                <td>{d.data.spread == null ? "-" : pct(d.data.spread, 2)}</td>
              </tr>
              <tr>
                <td>Sedute senza scambi</td>
                <td>{pct(d.data.zero_volume_share, 0)}</td>
              </tr>
            </tbody>
          </table>
          {d.data.notes.length ? <p className="small">{d.data.notes.join("; ")}.</p> : null}
          <div className="actions">
            <label className="field">
              Prova con un importo (€)
              <input value={draft} onChange={(e) => setDraft(e.target.value)} inputMode="decimal" />
            </label>
            <button
              onClick={() => {
                const v = Number(draft.replace(",", "."));
                setAmount(Number.isFinite(v) && v > 0 ? v : undefined);
              }}
            >
              Calcola
            </button>
          </div>
          <p className="small muted">
            {d.data.nota} Fonte dei prezzi: {d.data.fonte}.
          </p>
        </>
      ) : null}
    </div>
  );
}
