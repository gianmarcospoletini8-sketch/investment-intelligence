"use client";

// E se avessi...: quanto varrebbe oggi una scelta fatta in passato, al netto di costi e
// imposte, accanto a un riferimento (ADR 0122).

import type { Data } from "plotly.js";
import { useState } from "react";
import { ErrorNote } from "@/components/bits";
import { useTr } from "@/components/LangProvider";
import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import { api, type WhatIf, type WhatIfSide } from "@/lib/api";
import { money, pct } from "@/lib/format";

const SERIES_2 = "#8a8a85";

export default function WhatIfPage() {
  const tr = useTr();
  const [id, setId] = useState("AAPL");
  const [day, setDay] = useState("2020-01-02");
  const [amount, setAmount] = useState(10000);
  const [bench, setBench] = useState("SPY");
  const [fee, setFee] = useState(0);
  const [out, setOut] = useState<WhatIf | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setOut(
        await api.whatIf({
          id: id.trim().toUpperCase(),
          dal: day,
          importo: amount,
          confronto: bench.trim().toUpperCase(),
          commissione: fee,
        }),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const sides = [out?.titolo, out?.riferimento].filter(
    (s): s is WhatIfSide => !!s,
  );
  const rows: { label: string; get: (s: WhatIfSide) => string }[] = [
    {
      label: tr("Periodo", "Period"),
      get: (s) => `${s.dal} → ${s.al} (${s.anni})`,
    },
    {
      label: tr("Investito", "Invested"),
      get: (s) => money(s.investito, "EUR"),
    },
    {
      label: tr("Valore lordo oggi", "Gross value today"),
      get: (s) => money(s.valore_lordo, "EUR"),
    },
    {
      label: tr("Commissioni", "Commissions"),
      get: (s) => money(s.commissioni, "EUR"),
    },
    {
      label: tr("Imposta di bollo", "Stamp duty"),
      get: (s) => money(s.bollo, "EUR"),
    },
    {
      label: tr("Imposte sulla plusvalenza (26%)", "Capital gains tax (26%)"),
      get: (s) => money(s.imposte, "EUR"),
    },
    {
      label: tr("Netto in tasca", "Net in pocket"),
      get: (s) => money(s.netto, "EUR"),
    },
    {
      label: tr("Guadagno netto", "Net gain"),
      get: (s) => money(s.guadagno_netto, "EUR"),
    },
    {
      label: tr("Rendimento annuo lordo", "Gross annual return"),
      get: (s) => pct(s.rendimento_annuo_lordo),
    },
    {
      label: tr("Rendimento annuo netto", "Net annual return"),
      get: (s) => pct(s.rendimento_annuo_netto),
    },
    {
      label: tr("Perdita massima lungo la strada", "Max drawdown on the way"),
      get: (s) => pct(s.perdita_massima),
    },
  ];

  return (
    <>
      <h1>{tr("E se avessi…", "What if…")}</h1>
      <p className="muted">
        {tr(
          "Quanto varrebbe oggi una somma investita in passato, al netto di commissioni, bollo e imposte italiane, accanto a un riferimento. Serve a imparare dalle scelte fatte e non fatte.",
          "What a sum invested in the past would be worth today, net of commissions, stamp duty and Italian taxes, next to a benchmark. A way to learn from choices made and not made.",
        )}
      </p>
      <div className="card">
        <div className="actions">
          <label>
            {tr("Titolo o ETF", "Stock or ETF")}{" "}
            <input
              className="search"
              value={id}
              onChange={(e) => setId(e.target.value)}
              style={{ width: 100 }}
            />
          </label>
          <label>
            {tr("Dal", "From")}{" "}
            <input
              type="date"
              value={day}
              onChange={(e) => setDay(e.target.value)}
            />
          </label>
          <label>
            {tr("Importo (EUR)", "Amount (EUR)")}{" "}
            <input
              type="number"
              min={1}
              value={amount}
              onChange={(e) => setAmount(Number(e.target.value))}
              style={{ width: 110 }}
            />
          </label>
          <label>
            {tr("Confronto", "Benchmark")}{" "}
            <input
              className="search"
              value={bench}
              onChange={(e) => setBench(e.target.value)}
              style={{ width: 90 }}
            />
          </label>
          <label>
            {tr(
              "Commissione per operazione (EUR)",
              "Commission per trade (EUR)",
            )}{" "}
            <input
              type="number"
              min={0}
              value={fee}
              onChange={(e) => setFee(Number(e.target.value))}
              style={{ width: 80 }}
            />
          </label>
          <button onClick={() => void run()} disabled={busy || !id.trim()}>
            {busy
              ? tr("Calcolo...", "Calculating...")
              : tr("Calcola", "Calculate")}
          </button>
        </div>
        <ErrorNote error={error} />
      </div>
      {out ? (
        <div className="card">
          {sides.length ? (
            <>
              <table>
                <thead>
                  <tr>
                    <th />
                    {sides.map((s) => (
                      <th key={s.id}>{s.id}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.label}>
                      <td className="small">{r.label}</td>
                      {sides.map((s) => (
                        <td key={s.id}>{r.get(s)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              <TimeChart
                data={sides.map(
                  (s, i) =>
                    ({
                      type: "scatter",
                      mode: "lines",
                      x: s.percorso.map((p) => p.data),
                      y: s.percorso.map((p) => p.valore),
                      name: s.id,
                      line: { color: i === 0 ? SERIES_1 : SERIES_2, width: 2 },
                    }) as Data,
                )}
                layout={{
                  height: 300,
                  xaxis: { ...AXIS, type: "date" },
                  yaxis: {
                    ...AXIS,
                    title: { text: tr("EUR lordi", "Gross EUR") },
                  },
                }}
              />
            </>
          ) : (
            <p className="muted">{tr("Nessun risultato.", "No result.")}</p>
          )}
          {out.avvisi.length ? (
            <p className="small muted">{out.avvisi.join(" · ")}</p>
          ) : null}
          <p className="small muted">{out.nota}</p>
        </div>
      ) : null}
    </>
  );
}
