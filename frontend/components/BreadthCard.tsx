"use client";

import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

const STATE: Record<string, string> = {
  ampia:
    "Partecipazione ampia: la maggior parte dei titoli sale insieme all'indice",
  media: "Partecipazione nella media",
  stretta: "Partecipazione stretta: pochi titoli sono in tendenza positiva",
  non_valutabile: "Non valutabile",
};

/** Salute del mercato: quanti titoli dell'S&P 500 partecipano al movimento (ADR 0075). */
export default function BreadthCard() {
  const { data, error } = useLoad(() => api.marketBreadth(), []);
  if (error) return <ErrorNote error={error} />;
  if (!data) return null;
  if (data.stato === "non_valutabile" || data.sopra_200 == null) {
    return <p className="muted">Non disponibile: {data.motivo}.</p>;
  }
  const hist = data.storico ?? [];
  return (
    <div>
      <p>
        <strong>{STATE[data.stato]}</strong> (giorno {data.giorno},{" "}
        {data.titoli} titoli).
      </p>
      <div className="tiles">
        <Tile
          k="Sopra la media di 200 giorni"
          v={pct(data.sopra_200, 0)}
          sub={
            data.percentile_storico != null
              ? `più alto del ${pct(data.percentile_storico, 0)} dei giorni dal ${data.storia_dal}`
              : undefined
          }
        />
        <Tile
          k="Nuovi massimi / minimi di 52 settimane"
          v={`${data.massimi_52s} / ${data.minimi_52s}`}
          sub={`saldo medio 10 giorni ${num(data.media_10g_massimi_meno_minimi ?? 0, 1)}`}
        />
        <Tile
          k="S&P 500 contro versione a pesi uguali, 12 mesi"
          v={
            data.concentrazione == null
              ? "-"
              : `${data.concentrazione > 0 ? "+" : ""}${pct(data.concentrazione)}`
          }
          sub={
            data.sp500_12m != null && data.pesi_uguali_12m != null
              ? `${pct(data.sp500_12m)} contro ${pct(data.pesi_uguali_12m)}`
              : "manca lo storico di SPY o RSP"
          }
        />
      </div>
      {data.divergenza ? (
        <p className="warn-text">
          Divergenza: l&apos;indice è vicino al massimo di un anno ma meno della
          metà dei titoli è sopra la media di 200 giorni.
        </p>
      ) : null}
      {data.trainato_da_pochi ? (
        <p className="warn-text">
          Rialzo trainato da pochi giganti: l&apos;indice classico fa molto
          meglio di quello a pesi uguali.
        </p>
      ) : null}
      {hist.length ? (
        <TimeChart
          data={[
            {
              x: hist.map((r) => r.giorno),
              y: hist.map((r) => r.sopra_200 * 100),
              type: "scatter",
              mode: "lines",
              line: { color: SERIES_1 },
              name: "% sopra la media di 200 giorni",
            },
          ]}
          layout={{
            xaxis: AXIS,
            yaxis: {
              ...AXIS,
              title: { text: "% titoli sopra la media" },
              range: [0, 100],
            },
            showlegend: false,
          }}
        />
      ) : null}
      <p className="small muted">
        {data.nota} {data.regole}
      </p>
    </div>
  );
}
