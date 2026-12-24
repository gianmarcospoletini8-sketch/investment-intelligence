"use client";

import type { Data } from "plotly.js";
import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import { Tile, Warnings } from "@/components/bits";
import type { Backtest, BacktestPeriod, Estimate, RunSummary } from "@/lib/api";
import { num, pct } from "@/lib/format";

// Ordine fisso delle tinte categoriali: strategia = slot 1 (blu), benchmark = slot 2 (arancio).
const SERIES_2 = "#f47230";

const PARAM_LABEL: Record<string, string> = {
  lookback_mesi: "mesi del segnale",
  salta_mesi: "mesi esclusi",
  numero_titoli: "titoli",
  giorni: "sedute",
};

function params(p: Record<string, number>): string {
  const keys = Object.keys(p).filter((k) => !k.startsWith("_"));
  if (!keys.length) return "nessun parametro";
  return keys.map((k) => `${PARAM_LABEL[k] ?? k} ${num(p[k], 0)}`).join(", ");
}

function range(e: Estimate | undefined, f: (x: number) => string) {
  if (!e || e.low === null || e.high === null) return null;
  return `intervallo 95%: ${f(e.low)} / ${f(e.high)}`;
}

function NavChart({ p, name, height = 320 }: { p: BacktestPeriod; name: string; height?: number }) {
  const data: Data[] = [
    {
      type: "scatter",
      mode: "lines",
      name,
      x: p.nav.map((x) => x[0]),
      y: p.nav.map((x) => x[1]),
      line: { color: SERIES_1, width: 2 },
      hovertemplate: `${name}: %{y:,.3f}<extra></extra>`,
    },
  ];
  if (p.benchmark_nav.length) {
    data.push({
      type: "scatter",
      mode: "lines",
      name: "Benchmark comprato e tenuto",
      x: p.benchmark_nav.map((x) => x[0]),
      y: p.benchmark_nav.map((x) => x[1]),
      line: { color: SERIES_2, width: 2 },
      hovertemplate: "Benchmark: %{y:,.3f}<extra></extra>",
    });
  }
  return (
    <TimeChart
      data={data}
      layout={{
        height,
        hovermode: "x unified",
        showlegend: data.length > 1,
        legend: { orientation: "h", y: 1.08, x: 0 },
        xaxis: { ...AXIS, type: "date" },
        yaxis: { ...AXIS, title: { text: "valore di 1 euro investito" }, tickformat: ",.2f" },
      }}
    />
  );
}

function Metrics({ p }: { p: BacktestPeriod }) {
  const s = p.stats;
  const m = p.summary;
  return (
    <div className="tiles">
      <Tile
        k="Rendimento annuo"
        v={pct(s?.annual_return.value ?? m.annual_return)}
        sub={range(s?.annual_return, (x) => pct(x))}
      />
      <Tile
        k="Volatilita' annua"
        v={pct(s?.annual_volatility.value ?? m.annual_volatility)}
        sub={range(s?.annual_volatility, (x) => pct(x))}
      />
      <Tile
        k="Sharpe sul tasso a breve"
        v={num(s?.sharpe_lo.value ?? m.sharpe_annual, 2)}
        sub={s ? `${range(s.sharpe_lo, (x) => num(x, 2)) ?? ""} (Lo 2002)` : "su rendimento assoluto"}
      />
      <Tile k="Massimo calo" v={pct(s?.max_drawdown.depth ?? m.max_drawdown)} />
      {p.benchmark ? (
        <Tile
          k="Benchmark: rendimento annuo"
          v={pct(p.benchmark.annual_return)}
          sub={`Sharpe ${num(p.benchmark.sharpe_annual, 2)}, calo massimo ${pct(p.benchmark.max_drawdown)}`}
        />
      ) : null}
    </div>
  );
}

function ConfigTable({ rows, best }: { rows: RunSummary[]; best: Record<string, number> }) {
  const isBest = (r: RunSummary) => JSON.stringify(r.params) === JSON.stringify(best);
  return (
    <table className="small">
      <thead>
        <tr>
          <th>Configurazione</th>
          <th>Rendimento annuo</th>
          <th>Volatilita'</th>
          <th>Sharpe (senza tasso)</th>
          <th>Calo massimo</th>
          <th>Rotazione annua</th>
          <th>Costi (EUR)</th>
          <th>Imposte (EUR)</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>
            <td>
              {params(r.params)}
              {isBest(r) ? <strong> · scelta</strong> : null}
            </td>
            <td>{pct(r.annual_return)}</td>
            <td>{pct(r.annual_volatility)}</td>
            <td>{num(r.sharpe_annual, 2)}</td>
            <td>{pct(r.max_drawdown)}</td>
            <td>{pct(r.turnover_annual, 0)}</td>
            <td>{num(r.costs_eur, 0)}</td>
            <td>{num(r.taxes_eur, 0)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function BacktestView({ b }: { b: Backtest }) {
  const d = b.deflated;
  const cov = b.coverage;
  return (
    <>
      <p className="small muted">
        Strategia <strong>{b.strategy}</strong> · configurazione finale: {params(b.final_params)} · dati noti al{" "}
        {b.as_of.slice(0, 10)} · universo: {b.universo.join(", ")}
      </p>

      <h2>Sviluppo: configurazione finale</h2>
      <p className="small muted">
        Dal {b.development.summary.start} al {b.development.summary.end}. E&apos; la migliore delle {b.configs.length}{" "}
        configurazioni provate su questo periodo, quindi il risultato e&apos; ottimista: vedi sotto Sharpe deflazionato e
        walk-forward.
      </p>
      <Metrics p={b.development} />
      <NavChart p={b.development} name="Strategia" />

      <h2>Quanto fidarsi del risultato</h2>
      <div className="tiles">
        <Tile
          k="Sharpe deflazionato"
          v={pct(d.probability, 0)}
          sub={`probabilita' che lo Sharpe vero superi ${num(d.threshold_annual, 2)}, il massimo atteso per caso su ${d.trials} prove (${d.trials_in_this_run} in questa esecuzione)`}
        />
        <Tile
          k="Sharpe sopra zero"
          v={pct(d.probabilistic_vs_zero, 0)}
          sub="probabilita' senza correzione per le prove multiple"
        />
        <Tile
          k="Probabilita' di sovradattamento"
          v={b.pbo ? pct(b.pbo.probability, 0) : "n.d."}
          sub={
            b.pbo
              ? `quota di ${num(b.pbo.splits, 0)} divisioni del periodo in cui la migliore in stima finisce sotto la mediana fuori stima`
              : b.pbo_reason
          }
        />
      </div>

      <h2>Walk-forward (fuori campione)</h2>
      {b.walk_forward_oos ? (
        <>
          <p className="small muted">
            A ogni finestra si sceglie la configurazione migliore sul passato e la si prova sul periodo successivo, dopo una
            pausa di un periodo di ribilanciamento.
          </p>
          <Metrics p={b.walk_forward_oos} />
          <NavChart p={b.walk_forward_oos} name="Walk-forward" height={260} />
          <table className="small">
            <thead>
              <tr>
                <th>Stima fino al</th>
                <th>Prova</th>
                <th>Configurazione scelta</th>
                <th>Sharpe in stima</th>
                <th>Rendimento in prova</th>
              </tr>
            </thead>
            <tbody>
              {b.walk_forward.map((w, i) => (
                <tr key={i}>
                  <td>{w.train_end}</td>
                  <td>
                    {w.test_start} / {w.test_end}
                  </td>
                  <td>{params(w.chosen)}</td>
                  <td>{num(w.train_sharpe_annual, 2)}</td>
                  <td>{pct(w.test_return)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : (
        <p className="muted">Periodo troppo corto per il walk-forward.</p>
      )}

      <h2>Cassaforte</h2>
      {b.vault ? (
        <>
          <p className="small muted">
            Prova finale dal {b.cassaforte.dal} al {b.cassaforte.al}, mai usata per scegliere.
            {b.cassaforte.aperture_precedenti.length
              ? ` Attenzione: gia' aperta in precedenza (${b.cassaforte.aperture_precedenti.length}), il risultato non e' piu' fuori campione.`
              : " Prima apertura."}
          </p>
          <Metrics p={b.vault} />
          <NavChart p={b.vault} name="Strategia" height={260} />
        </>
      ) : (
        <p className="muted">
          Chiusa: dal {b.cassaforte.dal} al {b.cassaforte.al}. Si apre una sola volta, a strategia decisa.
          {b.cassaforte.aperture_precedenti.length
            ? ` Gia' aperta in precedenza per questo studio (${b.cassaforte.aperture_precedenti.length}).`
            : ""}
        </p>
      )}

      <h2>Configurazioni provate</h2>
      <ConfigTable rows={b.configs} best={b.final_params} />

      <h2>Copertura dei dati</h2>
      <ul className="plain small">
        <li>
          Universo medio {num(cov.avg_universe, 1)} titoli, in portafoglio in media {num(cov.avg_selected, 1)}; quota
          dedotta dai prezzi (senza eventi di quotazione) {pct(cov.deduced_share, 0)}.
        </li>
        <li>
          Eventi di quotazione: {cov.listing_events_official} ufficiali, {cov.listing_events_deduced} dedotti da elenchi.
          {cov.instruments_without_listing.length
            ? ` Senza eventi: ${cov.instruments_without_listing.join(", ")}.`
            : ""}
        </li>
        <li>
          Uscite dal listino: {cov.exits.length}
          {cov.exits.length
            ? ` (${cov.exits.map((e) => `${e.titolo} il ${e.data_uscita}`).join(", ")}); con rendimento di uscita ${Object.entries(
                b.exit_sensitivity,
              )
                .map(([k, v]) => `${k}: ${pct(v)} annuo`)
                .join(", ")}`
            : ""}
          .
        </li>
        <li>
          Ordini non eseguiti per mancanza di prezzo: {cov.unfilled_orders}; eseguiti alla chiusura per apertura mancante:{" "}
          {cov.executed_at_close}; giorni con cambio non aggiornato: {cov.stale_fx_days}.
        </li>
        {Object.entries(b.fonti).map(([k, f]) => (
          <li key={k}>
            {k}: prezzi {f.fonte} ({f.rettifica}), giorni da una sola fonte {pct(f.quota_giorni_fonte_singola, 0)}
          </li>
        ))}
      </ul>
      <Warnings items={b.avvisi} />
      <p className="small muted">{b.avvertenza}</p>
    </>
  );
}
