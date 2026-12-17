"use client";

import { useEffect, useState } from "react";
import { ErrorNote } from "@/components/bits";
import { api, type EmergencyPlan, type EmergencyRequest } from "@/lib/api";
import { money, num, pct } from "@/lib/format";

const KEY = "iip-fondo-emergenza";
const WORK: Record<string, string> = {
  stabile: "Lavoro stabile",
  a_termine: "Contratto a termine o precario",
  autonomo: "Lavoro autonomo, reddito variabile",
  pensionato: "Pensione",
};
const START: EmergencyRequest = {
  spese_mensili_eur: 2000,
  lavoro: "stabile",
  un_solo_reddito: false,
  persone_a_carico: 0,
  casa_di_proprieta: false,
  auto: false,
  liquidita_eur: 0,
  risparmio_mensile_eur: 0,
  correzione_mesi: 0,
};

/** Fondo di emergenza (ADR 0064). I dati restano solo in questo browser. */
export default function EmergencyFund() {
  const [f, setF] = useState<EmergencyRequest>(START);
  const [res, setRes] = useState<EmergencyPlan | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(KEY);
      if (saved) setF({ ...START, ...(JSON.parse(saved) as Partial<EmergencyRequest>) });
    } catch {
      /* dati salvati illeggibili: si riparte dai valori iniziali */
    }
  }, []);
  const set = <K extends keyof EmergencyRequest>(k: K, v: EmergencyRequest[K]) => setF({ ...f, [k]: v });
  const run = () => {
    setErr(null);
    window.localStorage.setItem(KEY, JSON.stringify(f));
    api.goalsEmergency(f).then(setRes).catch((e: Error) => setErr(e.message));
  };
  const numIn = (k: keyof EmergencyRequest, label: string) => (
    <label className="field">
      {label}
      <input type="number" value={f[k] as number} onChange={(e) => set(k, Number(e.target.value) as never)} />
    </label>
  );
  const box = (k: keyof EmergencyRequest, label: string) => (
    <label className="field">
      <span>
        <input type="checkbox" checked={f[k] as boolean} onChange={(e) => set(k, e.target.checked as never)} /> {label}
      </span>
    </label>
  );
  return (
    <div className="card">
      <h2>Fondo di emergenza</h2>
      <p className="small muted">
        Quanti mesi di spese tenere in liquidità prima di investire il resto. I dati restano solo in questo browser.
      </p>
      <div className="actions">
        {numIn("spese_mensili_eur", "Spese al mese (€)")}
        <label className="field">
          Lavoro
          <select value={f.lavoro} onChange={(e) => set("lavoro", e.target.value)}>
            {Object.entries(WORK).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        {numIn("persone_a_carico", "Persone a carico")}
        {numIn("liquidita_eur", "Liquidità di oggi (€)")}
        {numIn("risparmio_mensile_eur", "Risparmio al mese (€)")}
        {numIn("correzione_mesi", "Correzione (mesi, da -3 a +6)")}
      </div>
      <div className="actions">
        {box("un_solo_reddito", "Un solo reddito in famiglia")}
        {box("casa_di_proprieta", "Casa di proprietà")}
        {box("auto", "Auto")}
      </div>
      <button onClick={run}>Calcola</button>
      <ErrorNote error={err} />
      {res ? (
        <>
          <p>
            Tieni da parte <strong>{res.months} mesi</strong> di spese: <strong>{money(res.target_eur, "EUR")}</strong>.{" "}
            {res.gap_eur > 0
              ? `Mancano ${money(res.gap_eur, "EUR")}${
                  res.months_to_fill != null ? `, circa ${num(res.months_to_fill, 0)} mesi al risparmio indicato` : ""
                }: conviene completare il fondo prima di investire.`
              : `Il fondo è coperto: ${money(res.investable_eur, "EUR")} di liquidità si possono investire.`}
          </p>
          <ul className="small">
            {res.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          {res.liquidita ? (
            <p className="small muted">
              Liquidità senza rischio in euro oggi (BCE AAA 3 mesi, {res.liquidita.del}): {pct(res.liquidita.rendimento_annuo, 2)}
              {" "}l&apos;anno, circa {money(res.liquidita.interessi_annui_eur, "EUR")} sul fondo prima delle imposte.
            </p>
          ) : null}
          <p className="small muted">{res.avvertenza}</p>
        </>
      ) : null}
    </div>
  );
}
