"use client";

import { Warnings } from "@/components/bits";
import type { ConstructionProposal, ConstructionReport } from "@/lib/api";
import { num, pct } from "@/lib/format";

const HELP: Record<string, string> = {
  attuale: "i pesi di oggi",
  pesi_uguali: "1/N: il riferimento minimo da battere",
  inverso_volatilita: "piu' peso ai titoli che oscillano meno",
  varianza_minima: "la combinazione che oscillava meno, con la covarianza ridotta",
  parita_rischio: "ogni titolo porta la stessa quota di rischio",
  massimo_sharpe: "migliore rapporto rendimento/rischio con i rendimenti attesi che hai scritto",
};

function eur(x: number | null) {
  return x === null ? "-" : `${num(x, 0)} EUR`;
}

function Band({ lo, hi }: { lo: number | null; hi: number | null }) {
  if (lo === null || hi === null) return null;
  return (
    <div className="muted" style={{ fontSize: "0.85em" }}>
      {pct(lo, 0)}-{pct(hi, 0)}
    </div>
  );
}

export default function ConstructionView({
  c,
  reason,
}: {
  c: ConstructionReport | null | undefined;
  reason?: string | null;
}) {
  if (c === undefined)
    return <p className="muted small">Portafoglio calcolato prima delle proposte di pesi: premi Ricostruisci.</p>;
  if (c === null) return <p className="muted small">Proposte non disponibili: {reason ?? "motivo non indicato"}.</p>;
  const props = c.proposals;
  const methods = props.filter((p) => p.method !== "attuale");
  const current = props.find((p) => p.method === "attuale");
  const names = (props[0]?.weights ?? []).map((w) => w.instrument);
  const weightOf = (p: ConstructionProposal, k: string) => p.weights.find((w) => w.instrument === k);
  const hasMu = props.some((p) => p.expected_return !== null);
  return (
    <>
      <p className="small muted">
        Stessi titoli e stessa liquidita&apos; di oggi, pesi diversi per la parte investita. Covarianza dei rendimenti in euro di {num(c.observations, 0)} sedute (dal {c.start} al{" "}
        {c.end}), ridotta con Ledoit-Wolf (intensita&apos; {num(c.shrinkage, 2)}). Limiti: {pct(c.title_limit, 0)} per titolo,{" "}
        {pct(c.sector_limit, 0)} per settore, niente vendite allo scoperto. Sono proposte da confrontare, mai ordini.
      </p>
      <h3>Confronto</h3>
      <table className="small">
        <thead>
          <tr>
            <th>Metodo</th>
            <th className="num">Volatilita&apos; annua</th>
            <th className="num">VaR 1 giorno</th>
            <th className="num">ES</th>
            <th className="num">Titoli effettivi</th>
            <th className="num">Rischio del titolo piu&apos; rischioso</th>
            {hasMu ? <th className="num">Rendimento atteso</th> : null}
            <th className="num">Rotazione</th>
            <th className="num">Costi del passaggio</th>
            <th className="num">Imposte stimate</th>
          </tr>
        </thead>
        <tbody>
          {props.map((p) => (
            <tr key={p.method}>
              <td>
                <strong>{p.label}</strong>
                <div className="muted">{HELP[p.method]}</div>
              </td>
              <td className="num">{pct(p.volatility_annual)}</td>
              <td className="num">{pct(p.var, 2)}</td>
              <td className="num">{pct(p.es, 2)}</td>
              <td className="num">{num(p.effective_positions, 1)}</td>
              <td className="num">
                {p.top_risk[0]} {pct(p.top_risk[1], 0)}
              </td>
              {hasMu ? <td className="num">{pct(p.expected_return)}</td> : null}
              <td className="num">{p.turnover === null ? "-" : pct(p.turnover, 0)}</td>
              <td className="num">{eur(p.trading_cost_eur)}</td>
              <td className="num">{eur(p.tax_eur)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">
        VaR ed ES storici al {pct(c.level, 1)} sulla stessa finestra. Rotazione = quota del patrimonio da spostare.
        Costi con il modello del portafoglio (commissioni, spread, imposta sulle transazioni); imposte sulle vendite in
        guadagno solo se attive nel file.
      </p>
      <h3>Pesi proposti</h3>
      <table className="small">
        <thead>
          <tr>
            <th>Titolo</th>
            <th>Settore</th>
            {current ? <th className="num">Attuale</th> : null}
            {methods.map((p) => (
              <th key={p.method} className="num">
                {p.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {names.map((k) => {
            const first = weightOf(props[0], k);
            return (
              <tr key={k}>
                <td>
                  <strong>{k}</strong>
                </td>
                <td>{first?.sector ?? <span className="muted">-</span>}</td>
                {current ? <td className="num">{pct(weightOf(current, k)?.weight)}</td> : null}
                {methods.map((p) => {
                  const w = weightOf(p, k);
                  return (
                    <td key={p.method} className="num">
                      {pct(w?.weight)}
                      <Band lo={w?.low ?? null} hi={w?.high ?? null} />
                    </td>
                  );
                })}
              </tr>
            );
          })}
          {current ? (
            <tr>
              <td>
                <strong>Liquidita&apos;</strong>
              </td>
              <td />
              <td className="num">{pct(current.cash)}</td>
              {methods.map((p) => (
                <td key={p.method} className="num">
                  {pct(p.cash)}
                </td>
              ))}
            </tr>
          ) : null}
        </tbody>
      </table>
      <p className="small muted">
        Sotto ogni peso, l&apos;intervallo tra il 5% e il 95% ricalcolando i pesi su {num(c.samples, 0)} ricampionamenti
        della storia: un intervallo largo vuol dire che quel peso dipende molto dal caso.
      </p>
      <Warnings
        items={[...Object.entries(c.failures).map(([m, e]) => `${m}: ${e}`), ...c.notes]}
        title="Note sulle proposte"
      />
    </>
  );
}
