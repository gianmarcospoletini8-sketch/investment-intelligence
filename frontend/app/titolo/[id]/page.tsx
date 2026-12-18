"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import AnalystPanel from "@/components/AnalystPanel";
import DecisionAiPanel from "@/components/DecisionAi";
import EstimatesView from "@/components/EstimatesView";
import { DecisionDetail, DecisionHistoryView } from "@/components/DecisionView";
import { BuyChecklist } from "@/components/OperationalView";
import StatsView from "@/components/StatsView";
import TechnicalView from "@/components/TechnicalView";
import ValuationView from "@/components/ValuationView";
import NewsView from "@/components/NewsView";
import LiquidityView from "@/components/LiquidityView";
import RedFlagsView from "@/components/RedFlagsView";
import EarningsQualityView from "@/components/EarningsQualityView";
import QuarterReportView from "@/components/QuarterReportView";
import AnalogsView from "@/components/AnalogsView";
import SeasonalityView from "@/components/SeasonalityView";
import ShortInterestView from "@/components/ShortInterestView";
import InsiderView from "@/components/InsiderView";
import PayView from "@/components/PayView";
import SegmentsView from "@/components/SegmentsView";
import RisksView from "@/components/RisksView";
import WhyMovedView from "@/components/WhyMovedView";
import PeersView from "@/components/PeersView";
import SensitivityView from "@/components/SensitivityView";
import ChartNotes from "@/components/ChartNotes";
import { FundamentalsView, MultiplesView, PriceChart } from "@/components/Views";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type Comparables, type Valuation } from "@/lib/api";

export default function Titolo() {
  const id = decodeURIComponent(useParams<{ id: string }>().id);
  const [asOf, setAsOf] = useState("");
  // Scheda dell'elenco generale: vale anche per titoli ed ETF fuori dalla watchlist (ADR 0034).
  const info = useLoad(() => api.instrumentInfo(id), [id]);
  const item = info.data ? { valutabile: info.data.valutabile, peers: info.data.concorrenti } : undefined;
  const [adding, setAdding] = useState(false);
  async function addToWatchlist() {
    setAdding(true);
    setError(null);
    try {
      await api.addToWatchlist(id);
      info.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAdding(false);
    }
  }
  const prices = useLoad(() => api.prices(id, 730, asOf || undefined), [id, asOf]);
  const notes = useLoad(() => api.chartNotes(id), [id]);
  const tech = useLoad(() => api.technical(id, asOf || undefined), [id, asOf]);
  const stats = useLoad(() => api.statistics(id, asOf || undefined), [id, asOf]);
  const decisions = useLoad(() => api.decisions(asOf || undefined), [asOf]);
  const card = decisions.data?.schede.find((c) => c.id === id);
  const history = useLoad(() => api.decisionHistory(id), [id]);
  const estimates = useLoad(() => api.estimates(id, asOf || undefined), [id, asOf]);
  const [fund, setFund] = useState<Awaited<ReturnType<typeof api.fundamentals>> | null>(null);
  const [val, setVal] = useState<Valuation | null>(null);
  const [comp, setComp] = useState<Comparables | null>(null);
  const [busy, setBusy] = useState<"" | "val" | "comp">("");
  const [error, setError] = useState<string | null>(null);
  // Premio per il rischio azionario in punti percentuali; vuoto = valore del file .env.
  const [erp, setErp] = useState("");

  // Bilanci e ultimi calcoli salvati per questo titolo, senza ricalcolare.
  useEffect(() => {
    if (!item?.valutabile) return;
    api.fundamentals(id, asOf || undefined).then(setFund).catch((e: Error) => setError(e.message));
  }, [id, asOf, item?.valutabile]);
  useEffect(() => {
    api.calcRuns({ instrument: id, model: "dcf_fcff", limit: 1 }).then(async (r) => {
      if (r[0]) setVal({ ...((await api.calcRun(r[0].id)).output as unknown as Valuation), calc_run_id: r[0].id });
    });
    api.calcRuns({ instrument: id, model: "multiples", limit: 1 }).then(async (r) => {
      if (r[0]) setComp({ ...((await api.calcRun(r[0].id)).output as unknown as Comparables), calc_run_id: r[0].id });
    });
  }, [id]);

  async function run(kind: "val" | "comp") {
    setBusy(kind);
    setError(null);
    try {
      const erpNum = erp.trim() ? Number(erp.replace(",", ".")) / 100 : undefined;
      if (erpNum !== undefined && !(erpNum >= 0.02 && erpNum <= 0.1)) {
        throw new Error("Il premio per il rischio deve essere tra 2 e 10 (per cento).");
      }
      if (kind === "val") setVal(await api.valuate(id, asOf || undefined, erpNum));
      else setComp(await api.multiples(id, asOf || undefined));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  return (
    <>
      <h1>
        {id}
        {info.data?.nome ? <span className="muted" style={{ fontWeight: 400 }}> · {info.data.nome}</span> : null}
      </h1>
      {info.data && !info.data.in_watchlist ? (
        <div className="notice">
          <strong>Non e&apos; nella watchlist.</strong>{" "}
          {info.data.dati_al
            ? `Dati scaricati per la taratura (universo storico), prezzi fino al ${info.data.dati_al}: non si aggiornano ogni notte e non ha la scheda decisionale.`
            : "Nessun prezzo salvato per questo strumento: la pagina resta vuota finche' non si scaricano i dati."}{" "}
          {info.data.aggiungibile ? (
            <button className="secondary" onClick={addToWatchlist} disabled={adding} style={{ marginLeft: 6 }}>
              {adding ? "..." : "☆ Aggiungi alla watchlist"}
            </button>
          ) : info.data.motivo ? (
            <span className="muted">Non si puo&apos; aggiungere: {info.data.motivo}.</span>
          ) : null}
        </div>
      ) : null}
      <div className="actions" style={{ marginBottom: 16 }}>
        <label className="small">
          Dati noti al{" "}
          <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} max={new Date().toISOString().slice(0, 10)} />
        </label>
        <span className="small muted">
          {asOf ? "Vista storica: solo i dati gia' pubblicati entro quella data." : "Vuoto = oggi."}
        </span>
      </div>
      <ErrorNote error={error ?? info.error} />

      <section className="card">
        <h2>Prezzo</h2>
        <ErrorNote error={prices.error} />
        {prices.data ? (
          <PriceChart p={prices.data} notes={notes.data?.note ?? []} />
        ) : (
          <p className="muted small">Caricamento...</p>
        )}
        <ChartNotes id={id} notes={notes.data?.note ?? null} error={notes.error} onChange={notes.reload} />
      </section>

      <section className="card">
        <h2>Scheda decisionale</h2>
        <ErrorNote error={decisions.error} />
        {card ? (
          <>
            <p className="small muted">
              Scheda del {card.as_of?.slice(0, 10)}: si aggiorna ogni notte, oppure con &quot;Ricalcola ora&quot; nella pagina
              Decisioni. Descrive la situazione, non e&apos; un ordine di acquisto o di vendita.
            </p>
            <DecisionDetail c={card} />
            <h3>Storico della scheda</h3>
            {history.data ? <DecisionHistoryView h={history.data} /> : null}
          </>
        ) : !decisions.loading ? (
          <p className="muted small">Nessuna scheda salvata per {id}{asOf ? " a questa data" : ""}.</p>
        ) : null}
      </section>

      {card && !asOf ? (
        <section className="card" id="commento-ai">
          <h2>Commento AI e avvocato del diavolo</h2>
          <DecisionAiPanel id={id} evaluable={card.judgment !== "Non valutabile"} />
        </section>
      ) : null}

      {card && !asOf ? (
        <section className="card" id="prima-di-comprare">
          <h2>Prima di comprare</h2>
          <BuyChecklist id={id} />
        </section>
      ) : null}

      {item?.valutabile && info.data?.in_watchlist ? (
        <section className="card" id="sensibilita">
          <h2>Sensibilità a tassi, petrolio e dollaro</h2>
          <SensitivityView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      {item?.valutabile && info.data?.in_watchlist ? (
        <section className="card" id="movimento">
          <h2>Perché si è mosso</h2>
          <WhyMovedView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      {info.data ? (
        <section className="card" id="liquidita">
          <h2>Liquidità del titolo</h2>
          <LiquidityView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      {item?.valutabile && info.data?.in_watchlist ? (
        <section className="card" id="segmenti">
          <h2>Crescita per segmento</h2>
          <SegmentsView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      {item?.valutabile && info.data?.in_watchlist ? (
        <section className="card" id="compensi">
          <h2>Compensi contro risultati</h2>
          <PayView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      {item?.valutabile && info.data?.in_watchlist ? (
        <section className="card" id="rischi">
          <h2>Nuovi rischi nel 10-K</h2>
          <RisksView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      {item?.valutabile && info.data?.in_watchlist ? (
        <section className="card" id="campanelli">
          <h2>Campanelli d'allarme nei depositi</h2>
          <RedFlagsView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      <section className="card" id="stagionalita">
        <h2>Stagionalità</h2>
        <SeasonalityView id={id} asOf={asOf || undefined} />
      </section>

      <section className="card" id="analoghi">
        <h2>Analoghi storici</h2>
        <AnalogsView id={id} asOf={asOf || undefined} />
      </section>

      {item?.valutabile ? (
        <section className="card" id="posizioni-corte">
          <h2>Posizioni corte (scommesse al ribasso)</h2>
          <ShortInterestView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      {item?.valutabile ? (
        <section className="card" id="insider">
          <h2>Insider: acquisti e vendite dei dirigenti</h2>
          <InsiderView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      {item?.valutabile ? (
        <section className="card" id="ultimo-trimestre">
          <h2>Ultimo trimestre</h2>
          <QuarterReportView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      {item?.valutabile ? (
        <section className="card" id="qualita-bilanci">
          <h2>Qualità dei bilanci</h2>
          <EarningsQualityView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      {item?.valutabile && info.data?.in_watchlist ? (
        <section className="card" id="notizie">
          <h2>Notizie</h2>
          <NewsView id={id} asOf={asOf || undefined} />
        </section>
      ) : null}

      <section className="card">
        <h2>Analisi tecnica</h2>
        <p className="small muted">
          Indicatori calcolati con le formule degli autori su prezzi rettificati per gli split, solo con i dati noti alla
          data. Descrivono l&apos;andamento del prezzo: non sono un consiglio di acquisto o vendita.
        </p>
        <ErrorNote error={tech.error} />
        {tech.data ? <TechnicalView t={tech.data} /> : !tech.error ? <p className="muted small">Caricamento...</p> : null}
      </section>

      <section className="card">
        <h2>Rischio e rendimento</h2>
        <p className="small muted">
          Misure storiche con il loro margine di incertezza: descrivono il passato, non promettono rendimenti futuri.
        </p>
        <ErrorNote error={stats.error} />
        {stats.data ? <StatsView s={stats.data} /> : !stats.error ? <p className="muted small">Caricamento...</p> : null}
      </section>

      {item && !item.valutabile ? (
        <div className="notice">
          {info.data && !info.data.in_watchlist
            ? info.data.tipo === "titolo"
              ? "Emittente SEC non trovato: per questo titolo ci sono solo i prezzi."
              : "Per gli ETF e gli indici ci sono solo prezzi, rischio e analisi tecnica."
            : "Per bilanci e valutazione serve l'emittente: aggiungi \"subject\" (CIK per gli USA, LEI per l'Europa) a questo titolo in config/watchlist.json."}
        </div>
      ) : null}

      {item?.valutabile ? (
        <>
          <section className="card">
            <h2>Bilanci e indici</h2>
            {fund ? <FundamentalsView f={fund} /> : <p className="muted small">Caricamento...</p>}
          </section>

          <section className="card">
            <h2>Stime degli analisti (stima di terzi)</h2>
            <ErrorNote error={estimates.error} />
            {estimates.data ? <EstimatesView e={estimates.data} /> : null}
          </section>

          <section className="card">
            <h2>Valutazione: DCF, WACC, DDM</h2>
            <div className="actions" style={{ marginBottom: 12 }}>
              <button onClick={() => run("val")} disabled={busy !== ""}>
                {busy === "val" ? "Calcolo in corso..." : val ? "Ricalcola con i dati attuali" : "Calcola la valutazione"}
              </button>
              <label className="small">
                Premio per il rischio azionario{" "}
                <input
                  type="text"
                  inputMode="decimal"
                  size={4}
                  placeholder={val ? String(+(100 * (val.wacc.inputs.equity_risk_premium?.value ?? 0.05)).toFixed(2)).replace(".", ",") : "5"}
                  value={erp}
                  onChange={(e) => setErp(e.target.value)}
                />{" "}
                %
              </label>
              <span className="small muted">
                E&apos; un&apos;ipotesi: il riferimento piu&apos; usato e&apos; il premio implicito pubblicato ogni mese da A.
                Damodaran (NYU Stern). Vuoto = valore predefinito. Ogni calcolo viene salvato nello storico.
              </span>
            </div>
            {val ? <ValuationView v={val} /> : <p className="muted small">Nessuna valutazione salvata per {id}.</p>}
          </section>

          <section className="card">
            <h2>Confronto con i concorrenti (multipli)</h2>
            <div className="actions" style={{ marginBottom: 12 }}>
              <button className="secondary" onClick={() => run("comp")} disabled={busy !== ""}>
                {busy === "comp" ? "Calcolo in corso..." : "Calcola i multipli"}
              </button>
              {!item.peers.length ? (
                <span className="small muted">
                  Nessun concorrente scelto nella watchlist: si usano quelli automatici qui sotto.
                </span>
              ) : null}
            </div>
            <PeersView id={id} asOf={asOf || undefined} />
            {comp ? <MultiplesView c={comp} /> : null}
          </section>

          <section className="card">
            <h2>Analista AI</h2>
            <p className="small muted">
              Claude legge solo i risultati salvati qui sopra e li spiega. Non calcola e non cerca altri dati: ogni numero che
              scrive viene controllato.
            </p>
            {val?.calc_run_id ? (
              <AnalystPanel calcRunId={val.calc_run_id} comparablesRunId={comp?.calc_run_id} />
            ) : (
              <p className="muted small">Prima calcola una valutazione.</p>
            )}
          </section>
        </>
      ) : null}
    </>
  );
}
