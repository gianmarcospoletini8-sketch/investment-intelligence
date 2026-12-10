import type { BuyPlan } from "@/lib/api";
import { money, num, pct } from "@/lib/format";

/** Etichetta colorata dell'azione (compra a scaglioni, verifica, non comprare, ...). */
export function ActionBadge({ plan }: { plan: BuyPlan }) {
  return <span className={`action action-${plan.action}`}>{plan.label}</span>;
}

/** Scaglioni di acquisto: prezzo, quota della posizione, importo, raggiunto o no. */
export function TrancheList({ plan, compact = false }: { plan: BuyPlan; compact?: boolean }) {
  if (!plan.tranches.length) return <span className="muted">n.d.</span>;
  const band = (top: number, bottom: number | null) =>
    bottom !== null
      ? `${money(top, plan.currency)} - ${money(bottom, plan.currency)}`
      : `sotto ${money(top, plan.currency)}`;
  if (compact) {
    return (
      <div className="tranches">
        {plan.wait_until ? <div className="warn-text">prossimo acquisto dal {plan.wait_until}</div> : null}
        {plan.tranches.map((t) => (
          <div key={t.n} className={t.reached ? "reached" : "muted"}>
            {t.reached ? "● " : "○ "}
            {band(t.top, t.bottom)} · {pct(t.share, 0)}
            {t.amount_eur !== null ? ` · ${num(t.amount_eur, 0)} EUR` : ""}
            {t.below_bear ? " · sotto il Bear" : ""}
          </div>
        ))}
      </div>
    );
  }
  return (
    <table className="small">
      <thead>
        <tr>
          <th>Scaglione</th>
          <th>Prezzo</th>
          <th style={{ textAlign: "right" }}>Quota della posizione</th>
          {plan.position_eur !== null ? <th style={{ textAlign: "right" }}>Importo</th> : null}
          <th>Stato</th>
        </tr>
      </thead>
      <tbody>
        {plan.tranches.map((t) => (
          <tr key={t.n}>
            <td>{t.n}</td>
            <td>{band(t.top, t.bottom)}</td>
            <td style={{ textAlign: "right" }}>{pct(t.share, 0)}</td>
            {plan.position_eur !== null ? (
              <td style={{ textAlign: "right" }}>{num(t.amount_eur, 0)} EUR</td>
            ) : null}
            <td>
              {t.reached ? <strong>raggiunto</strong> : <span className="muted">non raggiunto</span>}
              {t.below_bear ? <span className="muted"> · sotto il Bear</span> : null}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Azione, motivi e scaglioni (regole fisse della piattaforma). */
export function PlanView({ plan }: { plan: BuyPlan }) {
  return (
    <div className="plan">
      <div>
        <ActionBadge plan={plan} />{" "}
        <span className="small muted">{plan.reasons.join("; ")}</span>
      </div>
      {plan.tranches.length ? (
        <>
          <TrancheList plan={plan} />
          <p className="small muted">
            Passo tra gli scaglioni {pct(plan.step, 1)} ({plan.step_source}); quote della posizione prevista:{" "}
            {plan.shares_rule}. Almeno 21 giorni tra un acquisto simulato e il successivo.
            {plan.action === "compra" ? ` Scaglioni raggiunti: ${pct(plan.reached_share, 0)} della posizione.` : ""}
            {plan.wait_until ? ` Prossimo acquisto non prima del ${plan.wait_until}.` : ""} Regole meccaniche della
            piattaforma, non consulenza finanziaria.
          </p>
        </>
      ) : null}
    </div>
  );
}
