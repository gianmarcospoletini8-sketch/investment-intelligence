"use client";

import { Tile, Warnings } from "@/components/bits";
import type { Estimate, FactorRegression, Statistics } from "@/lib/api";
import { num, pct } from "@/lib/format";

const MODEL_LABEL: Record<string, string> = {
  capm: "CAPM (solo mercato)",
  ff3: "Fama-French 3 fattori",
  ff5_mom: "Fama-French 5 fattori + momentum",
};
const FACTOR_LABEL: Record<string, string> = {
  "Mkt-RF": "Mercato",
  SMB: "Dimensione (piccole - grandi)",
  HML: "Valore (value - growth)",
  RMW: "Redditivita' (robuste - deboli)",
  CMA: "Investimenti (prudenti - aggressivi)",
  Mom: "Momentum",
};

function Range({ e, f }: { e: Estimate; f: (x: number) => string }) {
  return (
    <>
      intervallo 95%: {e.low === null ? "-" : f(e.low)} / {e.high === null ? "-" : f(e.high)}
    </>
  );
}

function Regression({ r }: { r: FactorRegression }) {
  const sig = (p: number) => (p < 0.05 ? "si'" : "no");
  return (
    <table className="small">
      <thead>
        <tr>
          <th>Coefficiente</th>
          <th>Stima</th>
          <th>Errore standard</th>
          <th>t</th>
          <th>Diverso da zero (5%)?</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td>Alfa (annuo {pct(r.alpha_annual)})</td>
          <td>{pct(r.alpha_monthly.value, 2)} al mese</td>
          <td>{pct(r.alpha_monthly.std_error, 2)}</td>
          <td>{num(r.alpha_monthly.t_stat, 2)}</td>
          <td>{sig(r.alpha_monthly.p_value)}</td>
        </tr>
        {r.betas.map((b) => (
          <tr key={b.name}>
            <td>{FACTOR_LABEL[b.name] ?? b.name}</td>
            <td>{num(b.value, 2)}</td>
            <td>{num(b.std_error, 2)}</td>
            <td>{num(b.t_stat, 2)}</td>
            <td>{sig(b.p_value)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function StatsView({ s }: { s: Statistics }) {
  const st = s.statistiche;
  const dd = st.max_drawdown;
  return (
    <>
      <div className="tiles">
        <Tile k="Rendimento annuo" v={pct(st.annual_return.value)} sub={<Range e={st.annual_return} f={(x) => pct(x)} />} />
        <Tile k="Volatilita' annua" v={pct(st.annual_volatility.value)} sub={<Range e={st.annual_volatility} f={(x) => pct(x)} />} />
        <Tile k="Sharpe" v={num(st.sharpe.value, 2)} sub={<Range e={st.sharpe} f={(x) => num(x, 2)} />} />
        <Tile k="Sortino" v={num(st.sortino.value, 2)} sub={<Range e={st.sortino} f={(x) => num(x, 2)} />} />
        <Tile
          k="Massimo calo"
          v={pct(dd.depth)}
          sub={`dal ${dd.peak} al ${dd.trough}; ${dd.recovery ? `recuperato il ${dd.recovery}` : "non ancora recuperato"}`}
        />
      </div>
      <p className="small muted">
        {st.observations} sedute dal {st.start} al {st.end}, rendimenti totali in {s.valuta} (fonte {s.fonte}). Tasso
        privo di rischio: {st.risk_free_used}. Intervalli: bootstrap a blocchi di {st.block_length} sedute in media,{" "}
        {st.samples} campioni. Sharpe secondo Lo (2002): {num(st.sharpe_lo.value, 2)} (
        <Range e={st.sharpe_lo} f={(x) => num(x, 2)} />
        ). Se un intervallo contiene lo zero, il dato non basta a dire che il valore sia davvero positivo o negativo.
      </p>
      <p className="small muted">
        Asimmetria {num(st.skewness, 2)}, curtosi in eccesso {num(st.excess_kurtosis, 2)}
        {st.jarque_bera_p < 0.05 ? ": rendimenti lontani da una distribuzione normale (code piu' spesse)." : "."}
      </p>
      <h3>Esposizione ai fattori</h3>
      {"motivo" in s.fattori ? (
        <div className="notice">{s.fattori.motivo}</div>
      ) : (
        <>
          <p className="small muted">
            {s.fattori.fonte}, regione {s.fattori.regione}, {s.fattori.mesi_disponibili} mesi (ultimo{" "}
            {s.fattori.ultimo_mese ?? "-"}). Errori standard di Newey-West.
          </p>
          {Object.entries(s.fattori.regressioni).map(([model, r]) => (
            <div key={model} style={{ marginBottom: 12, overflowX: "auto" }}>
              <strong className="small">{MODEL_LABEL[model] ?? model}</strong>
              {"motivo" in r ? (
                <p className="small muted">{r.motivo}</p>
              ) : (
                <>
                  <Regression r={r} />
                  <p className="small muted">
                    R quadro {num(r.r_squared, 2)} su {r.months} mesi.{" "}
                    {r.warnings.join(" ")}
                  </p>
                </>
              )}
            </div>
          ))}
        </>
      )}
      <Warnings items={[...s.avvisi, ...st.warnings]} title="Avvisi sui dati" />
    </>
  );
}
