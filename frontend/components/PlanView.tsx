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
        {plan.tranches.map((t) => (
          <div key={t.n} className={t.reached ? "reached" : "muted"}>
            {t.reached ? "● " : "○ "}
            {band(t.top, t.bottom)} · {pct(t.share, 0)}
            {t.amount_eur !== null ? ` · ${num(t.amount_eur, 0)} EUR` : ""}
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
            <td>{t.reached ? <strong>raggiunto</strong> : <span className="muted">non raggiunto</span>}</td>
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
            Si compra in tre parti sempre piu' grandi man mano che il prezzo scende sotto il prezzo di ingresso (30%,
            30%, 40% della posizione prevista).
            {plan.action === "compra" ? ` Scaglioni raggiunti: ${pct(plan.reached_share, 0)} della posizione.` : ""}
            {" "}Regole meccaniche della piattaforma, non consulenza finanziaria.
          </p>
        </>
      ) : null}
    </div>
  );
}
