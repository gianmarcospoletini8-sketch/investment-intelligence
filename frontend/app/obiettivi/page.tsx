"use client";

import { useState } from "react";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import EmergencyFund from "@/components/EmergencyFund";
import PersonalInflation from "@/components/PersonalInflation";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api, type GoalOutcome, type GoalResult, type PacResult } from "@/lib/api";
import { money, pct } from "@/lib/format";

function Num({ v, set, step = 1 }: { v: number; set: (x: number) => void; step?: number }) {
  return <input type="number" value={v} step={step} onChange={(e) => set(Number(e.target.value))} />;
}

function Pac({ ids }: { ids: string[] }) {
  const [titolo, setTitolo] = useState(ids.includes("VWRL") ? "VWRL" : ids[0] ?? "");
  const [importo, setImporto] = useState(200);
  const [comm, setComm] = useState(0);
  const [res, setRes] = useState<PacResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const run = () => {
    setErr(null);
    api
      .goalsPac({ titolo, importo_eur: importo, commissione_eur: comm })
      .then(setRes)
      .catch((e: Error) => setErr(e.message));
  };
  const p = res?.pac;
  return (
    <div className="card">
      <h2>PAC sullo storico</h2>
      <p className="small muted">
        Un versamento al mese al primo giorno di borsa del mese, con dividendi reinvestiti, bollo 0,2% e imposta del 26%
        sul guadagno alla fine. Confronto con la stessa somma investita tutta il primo giorno. Il PAC con regole mette da
        parte la stessa somma ma investe il doppio dopo un calo del 20% dal massimo dell'anno, una volta e mezza dopo il
        10%, la meta' vicino ai massimi.
      </p>
      <p>
        Strumento{" "}
        <select value={titolo} onChange={(e) => setTitolo(e.target.value)}>
          {ids.map((i) => (
            <option key={i}>{i}</option>
          ))}
        </select>{" "}
        versamento mensile EUR <Num v={importo} set={setImporto} step={50} /> commissione per acquisto EUR{" "}
        <Num v={comm} set={setComm} step={0.5} /> <button onClick={run}>Simula</button>
      </p>
      <ErrorNote error={err} />
      {res && p ? (
        <>
          <p className="small muted">
            Dal {p.start} al {p.end}: {p.payments} versamenti. {res.note.join("; ")}
          </p>
          <div className="tiles">
            <Tile k="Versato" v={money(p.invested_eur, "EUR")} />
            <Tile k="Valore finale dopo l'imposta" v={money(p.net_value_eur, "EUR")} sub={`imposta ${money(p.tax_eur, "EUR")}, bollo ${money(p.stamp_eur, "EUR")}`} />
            <Tile k="Rendimento annuo del PAC" v={pct(p.irr)} sub="tasso interno sui versamenti" />
            <Tile k="Unica soluzione" v={money(p.lump_net_value_eur, "EUR")} sub={`rendimento annuo ${pct(p.lump_irr)}`} />
            <Tile k="Momento peggiore" v={pct(p.worst_loss_vs_invested)} sub="valore rispetto al versato" />
            <Tile k="PAC trimestrale" v={money(res.trimestrale.net_value_eur, "EUR")} sub={`rendimento annuo ${pct(res.trimestrale.irr)}`} />
            {res.con_regole ? (
              <Tile
                k="PAC con regole"
                v={money(res.con_regole.net_value_eur, "EUR")}
                sub={`rendimento annuo ${pct(res.con_regole.irr)}; ${res.con_regole.boosted} acquisti maggiorati dopo un calo, ${res.con_regole.reduced} ridotti vicino ai massimi, ${money(res.con_regole.cash_left_eur, "EUR")} rimasti da parte`}
              />
            ) : null}
          </div>
          {p.curve ? (
            <TimeChart
              data={[
                { x: p.curve.map((c) => c.day), y: p.curve.map((c) => c.invested), name: "Versato", type: "scatter", line: { color: "#999999", shape: "hv" } },
                { x: p.curve.map((c) => c.day), y: p.curve.map((c) => c.value), name: "Valore", type: "scatter", line: { color: SERIES_1 } },
              ]}
              layout={{ height: 320, xaxis: AXIS, yaxis: { ...AXIS, title: { text: "EUR" } }, legend: { orientation: "h" } }}
            />
          ) : null}
          {res.finestre.prove ? (
            <p>
              Tutti i PAC di {res.finestre.anni} anni partiti ogni mese dello storico ({res.finestre.prove} prove): chiusi sopra
              il versato nel {pct(res.finestre.quota_sopra_versato)} dei casi, meglio dell&apos;unica soluzione nel{" "}
              {pct(res.finestre.quota_meglio_di_unica_soluzione)}; rendimento annuo dal {pct(res.finestre.irr_peggiore)} al{" "}
              {pct(res.finestre.irr_migliore)} (mediano {pct(res.finestre.irr_mediano)}).
            </p>
          ) : (
            <p className="small muted">Storico troppo corto per le finestre mobili.</p>
          )}
        </>
      ) : null}
    </div>
  );
}

function Outcome({ o, label }: { o: GoalOutcome; label: string }) {
  return (
    <Tile
      k={label}
      v={`${pct(o.probability, 0)} di probabilita'`}
      sub={`mediana ${money(o.final_real_percentiles["50"], "EUR")} di oggi; per l'80% servono ${
        o.monthly_for_80 === null ? "oltre il triplo" : money(o.monthly_for_80, "EUR")
      } al mese (rendimento medio usato ${pct(o.mean_annual_return)})`}
    />
  );
}

function Goal({ ids }: { ids: string[] }) {
  const [pesi, setPesi] = useState<{ id: string; w: number }[]>([{ id: ids.includes("VWRL") ? "VWRL" : ids[0] ?? "", w: 100 }]);
  const [iniziale, setIniziale] = useState(0);
  const [mensile, setMensile] = useState(300);
  const [anni, setAnni] = useState(20);
  const [obiettivo, setObiettivo] = useState(100000);
  const [infl, setInfl] = useState(2);
  const [prud, setPrud] = useState(5);
  const [res, setRes] = useState<GoalResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = () => {
    setErr(null);
    setBusy(true);
    api
      .goalsSimulate({
        pesi: Object.fromEntries(pesi.filter((p) => p.w > 0).map((p) => [p.id, p.w / 100])),
        iniziale_eur: iniziale,
        mensile_eur: mensile,
        anni,
        obiettivo_eur: obiettivo,
        inflazione: infl / 100,
        rendimento_prudente: prud / 100,
      })
      .then(setRes)
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };
  const path = res?.prudente.path_real_percentiles ?? [];
  return (
    <div className="card">
      <h2>Simulatore di obiettivi</h2>
      <p className="small muted">
        Diecimila futuri possibili ricuciti da blocchi di 12 mesi di rendimenti storici in euro (nessuna ipotesi di
        normalita&apos;). La variante prudente usa gli stessi movimenti con il rendimento medio che scegli tu, perche&apos;
        pochi anni di storia recente non diventino una promessa. Valori in euro di oggi, dopo costi, bollo e imposta.
      </p>
      {pesi.map((p, i) => (
        <p key={i}>
          <select value={p.id} onChange={(e) => setPesi(pesi.map((x, j) => (j === i ? { ...x, id: e.target.value } : x)))}>
            {ids.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>{" "}
          peso % <Num v={p.w} set={(w) => setPesi(pesi.map((x, j) => (j === i ? { ...x, w } : x)))} />{" "}
          {pesi.length > 1 ? <button className="secondary" onClick={() => setPesi(pesi.filter((_, j) => j !== i))}>Togli</button> : null}
        </p>
      ))}
      <p>
        <button className="secondary" onClick={() => setPesi([...pesi, { id: ids[0] ?? "", w: 0 }])}>Aggiungi strumento</button>
      </p>
      <p>
        Capitale iniziale EUR <Num v={iniziale} set={setIniziale} step={1000} /> versamento mensile EUR{" "}
        <Num v={mensile} set={setMensile} step={50} /> anni <Num v={anni} set={setAnni} /> obiettivo in euro di oggi{" "}
        <Num v={obiettivo} set={setObiettivo} step={5000} />
      </p>
      <p>
        Inflazione ipotizzata % <Num v={infl} set={setInfl} step={0.5} /> rendimento medio prudente % (ipotesi){" "}
        <Num v={prud} set={setPrud} step={0.5} />{" "}
        <button onClick={run} disabled={busy}>
          {busy ? "Simulazione..." : "Calcola la probabilita'"}
        </button>
      </p>
      <ErrorNote error={err} />
      {res ? (
        <>
          <p className="small muted">
            Rendimenti mensili dal {res.dati.dal} al {res.dati.al} ({res.dati.mesi} mesi).
          </p>
          <div className="tiles">
            <Outcome o={res.storico} label="Se il futuro somiglia allo storico" />
            <Outcome o={res.prudente} label="Variante prudente" />
            <Tile k="Totale versato" v={money(res.storico.invested_eur, "EUR")} />
          </div>
          {path.length ? (
            <Chart
              data={[
                { x: path.map((p) => p.anno), y: path.map((p) => p.p5), name: "5% peggiore", type: "scatter", line: { color: "#bbbbbb" } },
                { x: path.map((p) => p.anno), y: path.map((p) => p.p50), name: "mediana", type: "scatter", line: { color: SERIES_1 } },
                { x: path.map((p) => p.anno), y: path.map((p) => p.p95), name: "5% migliore", type: "scatter", line: { color: "#bbbbbb" } },
                { x: [1, anni], y: [obiettivo, obiettivo], name: "obiettivo", type: "scatter", line: { color: "#c0392b", dash: "dot" } },
              ]}
              layout={{ height: 320, xaxis: { ...AXIS, title: { text: "anni" } }, yaxis: { ...AXIS, title: { text: "EUR di oggi (prima dell'imposta)" } }, legend: { orientation: "h" } }}
            />
          ) : null}
          <p className="small muted">{res.avvertenza}</p>
        </>
      ) : null}
    </div>
  );
}

export default function Obiettivi() {
  const wl = useLoad(() => api.watchlist(), []);
  const ids = (wl.data ?? []).map((w) => w.id);
  return (
    <>
      <h1>PAC e obiettivi</h1>
      <ErrorNote error={wl.error} />
      <EmergencyFund />
      <PersonalInflation />
      {ids.length ? (
        <>
          <Pac ids={ids} />
          <Goal ids={ids} />
        </>
      ) : null}
    </>
  );
}
