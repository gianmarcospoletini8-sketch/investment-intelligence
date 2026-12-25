"use client";

import { useEffect, useState } from "react";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { SimulationView } from "@/components/SimulationView";
import type { CalibrationOutcome } from "@/lib/api";
import { api } from "@/lib/api";
import { amount, dateTime, num, pct } from "@/lib/format";

const ACTIONS = ["Compra a scaglioni", "Verifica", "Non comprare", "Non valutabile"];

function signed(x: number | null | undefined, d = 1): string {
  if (x === null || x === undefined) return "n.d.";
  return `${x > 0 ? "+" : ""}${pct(x, d)}`;
}

function OutcomeCells({ o }: { o: CalibrationOutcome }) {
  return (
    <>
      <td style={{ textAlign: "right" }}>{o.n}</td>
      <td style={{ textAlign: "right" }}>{o.n_with_outcome}</td>
      <td style={{ textAlign: "right" }}>{signed(o.mean_return)}</td>
      <td style={{ textAlign: "right" }}>{signed(o.mean_excess)}</td>
      <td style={{ textAlign: "right" }}>{pct(o.hit_rate, 0)}</td>
    </>
  );
}

const OUTCOME_HEAD = (
  <>
    <th style={{ textAlign: "right" }}>Schede</th>
    <th style={{ textAlign: "right" }} title="Schede con 12 mesi gia' passati">
      Con esito
    </th>
    <th style={{ textAlign: "right" }}>Rendimento medio 12 mesi</th>
    <th style={{ textAlign: "right" }} title="Rendimento meno quello dell'indice di riferimento del titolo">
      Rispetto all'indice
    </th>
    <th style={{ textAlign: "right" }} title="Quota di casi in cui il titolo ha battuto il suo indice">
      Battuto l'indice
    </th>
  </>
);

export function CalibrationView() {
  const s = useLoad(() => api.calibration(), []);
  const [years, setYears] = useState(10);
  const [historical, setHistorical] = useState(false);
  const [taxes, setTaxes] = useState(true);
  const [capital, setCapital] = useState<number | null>(null);
  const [euEtfs, setEuEtfs] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const data = s.data;
  useEffect(() => {
    if (!data?.in_corso) return;
    const h = setInterval(s.reload, 5_000);
    return () => clearInterval(h);
  }, [data?.in_corso, s.reload]);

  const start = async () => {
    setStarting(true);
    setError(null);
    try {
      await api.calibrationStart(years, historical, taxes, capital, euEtfs);
      s.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setStarting(false);
    }
  };

  const r = data?.ultima;
  const c = r?.riepilogo;
  const buys = c?.by_action["Compra a scaglioni"] ?? 0;
  return (
    <div>
      <div className="card">
        <div className="toolbar">
          <label>
            Anni da rigiocare{" "}
            <select value={years} onChange={(e) => setYears(Number(e.target.value))} disabled={!!data?.in_corso}>
              {(historical ? [3, 5, 8, 10, 12, 16] : [3, 5, 8, 10]).map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </label>
          {data?.universo_storico_pronto ? (
            <label title="A ogni fine mese i titoli del campione che erano nell'S&P 500 quel giorno (anche quelli usciti), e gli ETF dell'elenco come candidati del modello ETF">
              <input
                type="checkbox"
                checked={historical}
                disabled={!!data?.in_corso}
                onChange={(e) => {
                  setHistorical(e.target.checked);
                  if (!e.target.checked && years > 10) setYears(10);
                }}
              />{" "}
              Universo storico (S&P 500 alla data + ETF)
            </label>
          ) : null}
          <label title="26% a ogni vendita in guadagno con lo zainetto, bollo 0,2% l'anno; ogni curva vale quanto resterebbe vendendo tutto quel giorno">
            <input type="checkbox" checked={taxes} disabled={!!data?.in_corso} onChange={(e) => setTaxes(e.target.checked)} />{" "}
            Con imposte italiane
          </label>
          <label title="Fra quali ETF sceglie il modello ETF. Quelli americani hanno piu' storia ma dall'Italia non si comprano; quelli europei si comprano ma spesso hanno meno anni di prezzi">
            ETF del modello{" "}
            <select
              value={euEtfs ? "ucits" : "usa"}
              disabled={!!data?.in_corso}
              onChange={(e) => setEuEtfs(e.target.value === "ucits")}
            >
              <option value="usa">americani (storia lunga)</option>
              <option value="ucits">100 ETF europei</option>
            </select>
          </label>
          <label title="Con piu' capitale la commissione minima (2,50 euro) pesa meno sulle strategie con molti titoli">
            Capitale{" "}
            <select
              value={capital ?? ""}
              disabled={!!data?.in_corso}
              onChange={(e) => setCapital(e.target.value ? Number(e.target.value) : null)}
            >
              <option value="">quello del portafoglio simulato</option>
              {[10_000, 25_000, 50_000, 100_000].map((v) => (
                <option key={v} value={v}>
                  {amount(v, "EUR")}
                </option>
              ))}
            </select>
          </label>
          <button onClick={start} disabled={starting || !!data?.in_corso}>
            {data?.in_corso ? `Taratura in corso: ${data.fatti} di ${data.totale} mesi...` : "Avvia la taratura"}
          </button>
        </div>
        {data?.in_corso ? (
          <progress value={data.fatti} max={Math.max(1, data.totale)} aria-label="Avanzamento della taratura" />
        ) : null}
        <p className="small muted">
          Ci vogliono alcuni minuti (ogni mese ricalcola tutte le valutazioni). Non costa nulla e non salva schede.
        </p>
        <ErrorNote error={error ?? data?.errore ?? s.error} />
      </div>

      {!r || !c ? (
        !data?.in_corso && !s.loading ? <p className="muted">Nessuna taratura ancora: avviala qui sopra.</p> : null
      ) : (
        <>
          <p className="small muted">
            Taratura del {dateTime(r.creata)} · {r.anni} anni · premio per il rischio {pct(r.erp, 1)}
            {r.errori.length ? ` · ${r.errori.length} mesi non calcolati` : ""}
            {r.universo_storico
              ? ` · universo storico: ${r.universo_storico.stati["pronto"] ?? 0} titoli del campione con dati su ${r.universo_storico.campione}, ${r.universo_storico.etf} ETF candidati`
              : ""}
          </p>
          {r.simulazione?.elenco_etf === "ucits" ? (
            <p className="small muted">
              Modello ETF sui 100 ETF europei. L&apos;elenco e&apos; stato scelto oggi, fra i fondi che sono sopravvissuti e
              cresciuti: il risultato passato e&apos; un po&apos; piu&apos; bello di quello che si sarebbe potuto ottenere davvero.
            </p>
          ) : null}
          {r.dati_incompleti?.length ? (
            <div className="notice error">
              <strong>Dati incompleti: questa taratura non vale per le prove delle strategie.</strong>
              <ul className="plain small">
                {r.dati_incompleti.map((x, i) => (
                  <li key={i}>{x}</li>
                ))}
              </ul>
              Nei mesi senza questi dati i soldi restano fermi e il confronto con l&apos;S&amp;P 500 non e&apos; giusto. Fai
              doppio clic su aggiorna.bat (scarica 17 anni di cambi, tassi e prezzi della watchlist), poi rifai la taratura.
            </div>
          ) : null}
          <div className="notice">
            <strong>Cosa dice</strong>
            <ul className="plain">
              {c.findings.map((f, i) => (
                <li key={i}>{f}</li>
              ))}
            </ul>
          </div>
          <div className="tiles">
            <Tile k="Periodo" v={`${c.start?.slice(0, 4) ?? "n.d."} - ${c.end?.slice(0, 4) ?? "n.d."}`}
              sub={`${c.months} fine mese, dal ${c.start ?? "n.d."} al ${c.end ?? "n.d."}`}
            />
            <Tile k="Schede valutabili" v={num(c.evaluable, 0)} sub={`su ${num(c.observations, 0)}`} />
            <Tile
              k="Compra a scaglioni"
              v={num(buys, 0)}
              sub={c.evaluable ? `${pct(buys / c.evaluable, 1)} delle schede valutabili` : undefined}
            />
            <Tile
              k="Distanza tipica dall'ingresso"
              v={signed(c.distance_quantiles.mediana, 0)}
              sub={`10% dei casi piu' vicini: ${signed(c.distance_quantiles.p10, 0)}`}
            />
          </div>

          {r.simulazione?.risultati.length ? (
            <section className="card">
              <h2>Simulazione: {amount(r.simulazione.capitale, "EUR")} che seguono i segnali</h2>
              <SimulationView
                results={r.simulazione.risultati}
                capital={r.simulazione.capitale}
                best={c.best_signal}
                signalLabels={Object.fromEntries((c.signals ?? []).map((g) => [g.key, g.label]))}
                ruleLabels={r.simulazione.regole_vendita}
                core={r.simulazione.etf_base}
                modes={r.simulazione.modi_liquidita}
                etfs={r.simulazione.etf_candidati}
                weights={r.simulazione.pesi_modello}
                variantWeights={r.simulazione.pesi_varianti}
                cashRate={r.simulazione.tasso_liquidita}
                taxNote={r.simulazione.imposte}
                trials={r.simulazione.prove}
                outOfSample={r.simulazione.fuori_campione}
                distribution={r.simulazione.distribuzione}
                strategies={r.simulazione.strategie}
              />
            </section>
          ) : (
            <p className="small muted">
              La simulazione con {amount(10_000, "EUR")} compare dopo una nuova taratura.
            </p>
          )}

          {c.signals?.length ? (
            <section className="card">
              <h2>Segnali di acquisto a confronto</h2>
              <table className="small">
                <thead>
                  <tr>
                    <th>Segnale</th>
                    <th style={{ textAlign: "right" }}>Occasioni</th>
                    <th style={{ textAlign: "right" }}>Titoli</th>
                    <th style={{ textAlign: "right" }}>Con esito</th>
                    <th style={{ textAlign: "right" }} title="Rendimento a 12 mesi meno quello dell'indice del titolo">
                      Rispetto all'indice
                    </th>
                    <th style={{ textAlign: "right" }}>Battuto l'indice</th>
                    <th style={{ textAlign: "right" }}>Prima meta'</th>
                    <th style={{ textAlign: "right" }}>Seconda meta'</th>
                    <th>Stabile</th>
                  </tr>
                </thead>
                <tbody>
                  {c.signals.map((g) => (
                    <tr key={g.key} style={g.key === c.best_signal ? { fontWeight: 650 } : undefined}>
                      <td>
                        {g.label}
                        {g.key === c.best_signal ? " (migliore)" : ""}
                        <div className="muted" style={{ fontWeight: 400, maxWidth: 320 }}>
                          {g.rule}
                          {g.top_instruments.length ? ` · soprattutto ${g.top_instruments.join(", ")}` : ""}
                        </div>
                      </td>
                      <td style={{ textAlign: "right" }}>{g.buys}</td>
                      <td style={{ textAlign: "right" }}>{g.instruments}</td>
                      <td style={{ textAlign: "right" }}>{g.outcome.n_with_outcome}</td>
                      <td style={{ textAlign: "right" }}>{signed(g.outcome.mean_excess)}</td>
                      <td style={{ textAlign: "right" }}>{pct(g.outcome.hit_rate, 0)}</td>
                      <td style={{ textAlign: "right" }}>{signed(g.first_half_excess)}</td>
                      <td style={{ textAlign: "right" }}>{signed(g.second_half_excess)}</td>
                      <td>{g.stable ? "si'" : "no"}</td>
                    </tr>
                  ))}
                  <tr className="muted">
                    <td>tutte le schede</td>
                    <td colSpan={2}></td>
                    <td style={{ textAlign: "right" }}>{c.outcome_all.n_with_outcome}</td>
                    <td style={{ textAlign: "right" }}>{signed(c.outcome_all.mean_excess)}</td>
                    <td style={{ textAlign: "right" }}>{pct(c.outcome_all.hit_rate, 0)}</td>
                    <td colSpan={3}></td>
                  </tr>
                </tbody>
              </table>
              <p className="small muted">
                Stabile = meglio della media di tutte le schede sia nella prima sia nella seconda meta' del periodo. Il
                migliore e' quello stabile con il risultato piu' alto e almeno 30 esiti; se nessuno lo e', nessun segnale
                viene scelto. I segnali usano solo dati noti a ogni data; i primi anni servono a costruire la storia di
                ogni titolo.
              </p>
            </section>
          ) : null}

          <section className="card">
          <h2>E se il prezzo di ingresso fosse piu' alto?</h2>
          <table className="small">
            <thead>
              <tr>
                <th>Ingresso</th>
                <th style={{ textAlign: "right" }}>Occasioni</th>
                <th style={{ textAlign: "right" }}>Quota delle schede</th>
                <th style={{ textAlign: "right" }}>Mesi con almeno una</th>
                {OUTCOME_HEAD}
              </tr>
            </thead>
            <tbody>
              {c.what_if.map((w) => (
                <tr key={w.entry_raised_by}>
                  <td>{w.entry_raised_by === 0 ? "regole di oggi" : `+${pct(w.entry_raised_by, 0)}`}</td>
                  <td style={{ textAlign: "right" }}>{w.buys}</td>
                  <td style={{ textAlign: "right" }}>{pct(w.share, 1)}</td>
                  <td style={{ textAlign: "right" }}>{w.months_with_buy}</td>
                  <OutcomeCells o={w.outcome} />
                </tr>
              ))}
              <tr className="muted">
                <td>tutte le schede</td>
                <td colSpan={3}></td>
                <OutcomeCells o={c.outcome_all} />
              </tr>
            </tbody>
          </table>
          <p className="small muted">
            Un ingresso piu' alto di 20 punti vuol dire comprare quando il prezzo e' fino al 20% sopra il prezzo di
            ingresso di oggi (stesse regole su qualita' e confidenza). Conviene solo se le occasioni in piu' sono andate
            meglio di tutte le schede.
          </p>
          </section>

          <section className="card">
          <h2>Cosa e' successo dopo, per azione</h2>
          <table className="small">
            <thead>
              <tr>
                <th>Azione</th>
                {OUTCOME_HEAD}
              </tr>
            </thead>
            <tbody>
              {Object.entries(c.outcome_by_action).map(([a, o]) => (
                <tr key={a}>
                  <td>{a}</td>
                  <OutcomeCells o={o} />
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small muted">
            Legame tra distanza dall'ingresso e rendimento rispetto all'indice (Spearman):{" "}
            {c.spearman === null
              ? "non calcolabile"
              : `${num(c.spearman, 2)} (p = ${num(c.spearman_p, 3)}, ${c.spearman_n} casi). Negativo = piu' vicino all'ingresso, meglio dopo.`}
          </p>
          </section>

          <section className="card">
          <h2>Azioni per anno</h2>
          <table className="small">
            <thead>
              <tr>
                <th>Anno</th>
                {ACTIONS.map((a) => (
                  <th key={a} style={{ textAlign: "right" }}>
                    {a}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(c.by_year).map(([y, row]) => (
                <tr key={y}>
                  <td>{y}</td>
                  {ACTIONS.map((a) => (
                    <td key={a} style={{ textAlign: "right" }}>
                      {row[a] ?? 0}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          </section>

          <section className="card">
          <h2>Per titolo</h2>
          <table className="small">
            <thead>
              <tr>
                <th>Titolo</th>
                <th style={{ textAlign: "right" }}>Mesi</th>
                <th style={{ textAlign: "right" }}>Compra</th>
                <th style={{ textAlign: "right" }}>Verifica</th>
                <th style={{ textAlign: "right" }}>Non valutabile</th>
                <th style={{ textAlign: "right" }}>Distanza mediana</th>
                <th style={{ textAlign: "right" }}>Distanza minima</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(c.by_instrument).map(([id, x]) => (
                <tr key={id}>
                  <td>{id}</td>
                  <td style={{ textAlign: "right" }}>{x.osservazioni}</td>
                  <td style={{ textAlign: "right" }}>{x.compra}</td>
                  <td style={{ textAlign: "right" }}>{x.verifica}</td>
                  <td style={{ textAlign: "right" }}>{x.non_valutabile}</td>
                  <td style={{ textAlign: "right" }}>{signed(x.distanza_mediana, 0)}</td>
                  <td style={{ textAlign: "right" }}>{signed(x.distanza_minima, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </section>
          <p className="small muted">{r.avvertenza}</p>
        </>
      )}
    </div>
  );
}
