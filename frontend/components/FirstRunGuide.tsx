"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useLoad } from "@/components/bits";
import { useTr } from "@/components/LangProvider";
import { api, type FirstRunStep } from "@/lib/api";

const HIDDEN_KEY = "iip_guida_primo_avvio_chiusa";

function Step({ s }: { s: FirstRunStep }) {
  const tr = useTr();
  return (
    <li className={s.fatto ? "muted" : undefined}>
      {s.fatto ? "✓" : s.obbligatorio ? "●" : "○"} <strong>{s.titolo}</strong>
      {s.obbligatorio ? (
        ""
      ) : (
        <span className="small muted">
          {" "}
          {tr("(facoltativo)", "(optional)")}
        </span>
      )}
      <span className="small"> — {s.perche}</span>
      {s.come ? (
        <div className="small" style={{ margin: "2px 0 6px 18px" }}>
          {s.come}{" "}
          {s.link ? <Link href={s.link}>{tr("Vai", "Go")}</Link> : null}
        </div>
      ) : null}
    </li>
  );
}

/** Guida al primo avvio (ADR 0099): i passi di configurazione fatti e quelli che mancano.
 * Aperta finche' manca un passo obbligatorio; poi si puo' chiudere. */
export default function FirstRunGuide() {
  const tr = useTr();
  const guide = useLoad(() => api.firstRun(), []);
  const [hidden, setHidden] = useState(true);
  useEffect(() => {
    setHidden(window.localStorage.getItem(HIDDEN_KEY) === "1");
  }, []);
  const g = guide.data;
  if (!g) return null;
  const optionalMissing = g.passi.filter(
    (s) => !s.fatto && !s.obbligatorio,
  ).length;
  if (g.pronto && (hidden || optionalMissing === 0)) return null;
  const hide = () => {
    window.localStorage.setItem(HIDDEN_KEY, "1");
    setHidden(true);
  };
  return (
    <section className="card">
      <h2>{tr("Guida al primo avvio", "First-run guide")}</h2>
      <p className="small muted">
        {tr(
          `${g.fatti} passi su ${g.totale} fatti.`,
          `${g.fatti} of ${g.totale} steps done.`,
        )}{" "}
        {g.pronto
          ? tr(
              "La piattaforma funziona: i passi facoltativi aggiungono fonti, avvisi e sicurezza.",
              "The platform works: optional steps add sources, alerts and safety.",
            )
          : tr(
              "Mancano passi necessari (●): senza, alcune pagine restano vuote.",
              "Required steps are missing (●): without them some pages stay empty.",
            )}{" "}
        {tr(
          "Le chiavi non vengono mai mostrate: si vede solo se ci sono.",
          "Keys are never shown: only whether they are set.",
        )}
      </p>
      <ul className="plain-list">
        {g.passi.map((s) => (
          <Step key={s.chiave} s={s} />
        ))}
      </ul>
      {g.pronto ? (
        <button className="secondary" onClick={hide}>
          {tr("Nascondi la guida", "Hide the guide")}
        </button>
      ) : null}
    </section>
  );
}
