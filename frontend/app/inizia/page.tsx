"use client";

// Inizia qui: le cinque domande, la modalita' consigliata e cosa fare questo mese (ADR 0055).

import { useEffect, useState } from "react";
import { ErrorNote, Tile, Warnings, useLoad } from "@/components/bits";
import {
  api,
  type InvestorProfile,
  type ModeHolding,
  type ModeKey,
  type ModePlan,
  type ModeSuggestion,
  type ModesOverview,
  type Promotion,
} from "@/lib/api";
import { money, pct } from "@/lib/format";

const ORDER: ModeKey[] = ["nucleo_satellite", "pilota", "prudente", "cacciatore", "fattori"];

const DEFAULT_PROFILE: InvestorProfile = {
  obiettivo: "crescita",
  anni: 15,
  calo_massimo: 0.35,
  tempo: "poco",
  aziende: false,
  iniziale_eur: 10000,
  mensile_eur: 300,
  obiettivo_eur: null,
};

const DROPS: { v: number; label: string }[] = [
  { v: 0.1, label: "Venderei se 10.000 EUR diventassero 9.000 (calo del 10%)" },
  { v: 0.2, label: "Resto investito fino a 8.000 EUR (calo del 20%)" },
  { v: 0.35, label: "Resto investito fino a 6.500 EUR (calo del 35%)" },
  { v: 0.5, label: "Resto investito anche a 5.000 EUR (calo del 50%)" },
];

const GOALS: { v: InvestorProfile["obiettivo"]; label: string }[] = [
  { v: "crescita", label: "Far crescere i risparmi" },
  { v: "pensione", label: "Pensione" },
  { v: "casa", label: "Casa" },
  { v: "figli", label: "Studi dei figli" },
  { v: "altro", label: "Altro" },
];

const SLEEVES: Record<string, string> = {
  mondo: "ETF mondiale",
  obbligazioni: "Titoli di Stato in euro",
  oro: "Oro",
  satellite: "Strategia del satellite",
  occasioni: "Occasioni dalle schede",
};

function Num({ v, set, step = 1 }: { v: number; set: (x: number) => void; step?: number }) {
  return <input type="number" value={v} step={step} onChange={(e) => set(Number(e.target.value))} />;
}

function Questions({
  p,
  setP,
  tempi,
  onAsk,
  busy,
}: {
  p: InvestorProfile;
  setP: (p: InvestorProfile) => void;
  tempi: Record<string, string>;
  onAsk: () => void;
  busy: boolean;
}) {
  const up = (x: Partial<InvestorProfile>) => setP({ ...p, ...x });
  return (
    <div className="card">
      <h2>1. Le cinque domande</h2>
      <div className="grid2">
        <div>
          <label className="field">
            A cosa ti servono questi soldi?
            <select value={p.obiettivo} onChange={(e) => up({ obiettivo: e.target.value as InvestorProfile["obiettivo"] })}>
              {GOALS.map((g) => (
                <option key={g.v} value={g.v}>
                  {g.label}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Fra quanti anni ti serviranno?
            <Num v={p.anni} set={(anni) => up({ anni })} />
          </label>
          <label className="field">
            Se il mercato crollasse, fino a che punto resteresti investito?
            <select value={p.calo_massimo} onChange={(e) => up({ calo_massimo: Number(e.target.value) })}>
              {DROPS.map((d) => (
                <option key={d.v} value={d.v}>
                  {d.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div>
          <label className="field">
            Quanto tempo vuoi dedicarci?
            <select value={p.tempo} onChange={(e) => up({ tempo: e.target.value as InvestorProfile["tempo"] })}>
              {Object.entries(tempi).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <input type="checkbox" checked={p.aziende} onChange={(e) => up({ aziende: e.target.checked })} style={{ display: "inline", width: "auto" }} />{" "}
            Mi piace studiare le singole aziende
          </label>
          <label className="field">
            Capitale iniziale (EUR)
            <Num v={p.iniziale_eur} set={(iniziale_eur) => up({ iniziale_eur })} step={1000} />
          </label>
          <label className="field">
            Versamento mensile (EUR)
            <Num v={p.mensile_eur} set={(mensile_eur) => up({ mensile_eur })} step={50} />
          </label>
          <label className="field">
            Cifra da raggiungere, in euro di oggi (facoltativa)
            <input
              type="number"
              value={p.obiettivo_eur ?? ""}
              step={5000}
              onChange={(e) => up({ obiettivo_eur: e.target.value === "" ? null : Number(e.target.value) })}
            />
          </label>
        </div>
      </div>
      <button onClick={onAsk} disabled={busy}>
        {busy ? "Calcolo..." : "Trova la mia modalita'"}
      </button>
    </div>
  );
}

function Quotes({ q }: { q: Record<string, number> }) {
  return (
    <span>
      {Object.entries(q)
        .map(([k, v]) => `${pct(v, 0)} ${SLEEVES[k] ?? k}`)
        .join(" + ")}
    </span>
  );
}

function ModeCards({
  ov,
  chosen,
  recommended,
  onChoose,
}: {
  ov: ModesOverview;
  chosen: ModeKey | null;
  recommended: ModeKey | null;
  onChoose: (m: ModeKey) => void;
}) {
  return (
    <div className="grid3">
      {ORDER.map((k) => {
        const m = ov.modalita[k];
        return (
          <div key={k} className={k === recommended ? "verdict" : "trial-text"}>
            <h4>
              {m.nome}
              {k === recommended ? " (consigliata per te)" : ""}
              {k === chosen ? " - scelta" : ""}
            </h4>
            <p className="small">
              <b>Per chi:</b> {m.per_chi}
            </p>
            <p className="small">{m.cosa_fa}</p>
            <p className="small muted">
              Metodi: {m.metodi.join("; ")}. Tempo: {m.tempo}.
            </p>
            {k === "fattori" && ov.promozione.scelta !== "multifattore" ? (
              <p className="small warn-text">Oggi non disponibile: la strategia a fattori non ha superato tutte le prove.</p>
            ) : null}
            <button onClick={() => onChoose(k)} disabled={k === chosen}>
              {k === chosen ? "Scelta" : "Scegli questa"}
            </button>
          </div>
        );
      })}
    </div>
  );
}

function SuggestionView({ s, names }: { s: ModeSuggestion; names: Record<ModeKey, string> }) {
  const g = s.obiettivo;
  return (
    <div className="card">
      <h2>2. La modalita' adatta a te: {names[s.consigliata]}</h2>
      <p>{s.motivo}</p>
      <p className="small">
        Quote: <Quotes q={s.quote} />
      </p>
      <Warnings items={s.avvisi} title="Da sapere" />
      {g ? (
        <>
          <div className="tiles">
            <Tile
              k="Se il futuro somiglia allo storico"
              v={`${pct(g.storico.probability, 0)} di probabilita'`}
              sub={`mediana ${money(g.storico.final_real_percentiles["50"], "EUR")} di oggi`}
            />
            <Tile
              k="Variante prudente"
              v={`${pct(g.prudente.probability, 0)} di probabilita'`}
              sub={`per l'80% servono ${g.prudente.monthly_for_80 === null ? "oltre il triplo" : money(g.prudente.monthly_for_80, "EUR")} al mese`}
            />
            <Tile k="5% dei casi peggiori" v={money(g.prudente.final_real_percentiles["5"], "EUR")} sub="euro di oggi, variante prudente" />
          </div>
          <p className="small muted">
            Probabilita' di arrivare all&apos;obiettivo, dopo costi, bollo e imposte (rendimenti mensili dal {g.dati.dal} al {g.dati.al}).{" "}
            {g.note_modalita.join("; ")}
          </p>
        </>
      ) : s.obiettivo_motivo ? (
        <p className="small muted">Probabilita' dell&apos;obiettivo: {s.obiettivo_motivo}.</p>
      ) : null}
    </div>
  );
}

function PlanView({
  plan,
  positions,
  setPositions,
  commission,
  setCommission,
  onSave,
  busy,
}: {
  plan: ModePlan;
  positions: Record<string, ModeHolding>;
  setPositions: (x: Record<string, ModeHolding>) => void;
  commission: number;
  setCommission: (x: number) => void;
  onSave: () => void;
  busy: boolean;
}) {
  const p = plan.piano;
  const ids = Array.from(new Set([...p.pesi.map((w) => w.id), ...Object.keys(positions)]));
  const [extra, setExtra] = useState("");
  const setPos = (id: string, x: Partial<ModeHolding>) =>
    setPositions({ ...positions, [id]: { ...(positions[id] ?? { valore_eur: 0, versato_eur: null }), ...x } });
  return (
    <div className="card">
      <h2>
        3. Cosa fare questo mese ({plan.mese}): {plan.nome}
      </h2>
      <p className="small muted">
        Con il bot Telegram attivo ricevi questo piano all&apos;inizio di ogni mese, con una pagella breve
        dall&apos;Arena, e un messaggio subito se cambia la strategia del satellite.
      </p>
      <div className="tiles">
        <Tile k="Oggi possiedi" v={money(p.totale_attuale_eur, "EUR")} />
        <Tile k="Versamento del mese" v={money(p.versamento_eur, "EUR")} />
        <Tile k="Dopo gli ordini" v={money(p.totale_dopo_eur, "EUR")} />
      </div>
      {p.ordini.length ? (
        <table className="small plan">
          <thead>
            <tr>
              <th>Azione</th>
              <th>Strumento</th>
              <th>Codice e ISIN</th>
              <th>Importo</th>
              <th>Perche'</th>
              <th>Imposta stimata</th>
            </tr>
          </thead>
          <tbody>
            {p.ordini.map((o, i) => (
              <tr key={i}>
                <td>
                  <span className={`action action-${o.azione}`}>{o.azione}</span>
                </td>
                <td>
                  {o.nome}
                  <div className="muted">{SLEEVES[o.gruppo] ?? o.gruppo}</div>
                </td>
                <td>
                  {o.codice ?? o.id}
                  {o.isin ? <div className="muted">{o.isin}</div> : null}
                </td>
                <td className="nowrap">{money(o.importo_eur, "EUR")}</td>
                <td>{o.motivo}</td>
                <td className="nowrap">{o.imposta_stimata_eur === null ? "" : money(o.imposta_stimata_eur, "EUR")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p>Nessun ordine questo mese.</p>
      )}
      <p className="small muted">Gli importi sono in euro: arrotonda alle quote intere che il tuo conto permette.</p>
      <Warnings items={[...plan.note, ...p.avvisi]} title="Da sapere" />
      {plan.dettagli.satellite ? (
        <p className="small">
          Satellite: {plan.dettagli.satellite.nome}, lista del {plan.dettagli.satellite.data_pesi}. Si rivede a fine marzo, giugno,
          settembre e dicembre.
        </p>
      ) : null}
      <h3>Quote</h3>
      <table className="small">
        <thead>
          <tr>
            <th>Strumento</th>
            <th>Obiettivo</th>
            <th>Oggi</th>
            <th>Dopo gli ordini</th>
          </tr>
        </thead>
        <tbody>
          {p.pesi.map((w) => (
            <tr key={w.id}>
              <td>
                {w.nome} <span className="muted">({w.id})</span>
              </td>
              <td>{pct(w.obiettivo)}</td>
              <td>{w.attuale === null ? "n.d." : pct(w.attuale)}</td>
              <td>{pct(w.dopo)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>Quanto possiedi oggi</h3>
      <p className="small muted">
        Valore attuale di ogni strumento e quanto ci hai versato (serve solo a stimare le imposte di una vendita). Restano sul tuo
        PC, nel file config/profilo_investitore.json.
      </p>
      <table className="small">
        <thead>
          <tr>
            <th>Strumento</th>
            <th>Valore oggi (EUR)</th>
            <th>Versato (EUR)</th>
          </tr>
        </thead>
        <tbody>
          {ids.map((id) => (
            <tr key={id}>
              <td>{id}</td>
              <td>
                <Num v={positions[id]?.valore_eur ?? 0} set={(v) => setPos(id, { valore_eur: v })} step={100} />
              </td>
              <td>
                <input
                  type="number"
                  value={positions[id]?.versato_eur ?? ""}
                  step={100}
                  onChange={(e) => setPos(id, { versato_eur: e.target.value === "" ? null : Number(e.target.value) })}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="actions">
        <input placeholder="altro codice, es. ENI" value={extra} onChange={(e) => setExtra(e.target.value.toUpperCase())} />
        <button
          onClick={() => {
            if (extra) setPos(extra, {});
            setExtra("");
          }}
        >
          Aggiungi strumento
        </button>
        <label>
          Commissione per ordine EUR <Num v={commission} set={setCommission} step={0.5} />
        </label>
        <button onClick={onSave} disabled={busy}>
          {busy ? "Salvo..." : "Salva e ricalcola"}
        </button>
      </p>
    </div>
  );
}

function Checks({ promo, names }: { promo: Promotion; names: Record<string, string> }) {
  const mark = (x: boolean | null) => (x === null ? "da fare" : x ? "superata" : "non superata");
  return (
    <div className="card">
      <h2>Le prove delle strategie per il satellite</h2>
      <p className="small muted">
        Una strategia guida il satellite solo se, nella Taratura con l&apos;universo storico, batte l&apos;S&amp;P 500 in entrambe le
        meta&apos; del periodo sia a 10 sia a 16 anni, e se la probabilita&apos; che sia merito e non fortuna (corretta per il numero di
        prove fatte) e&apos; almeno del 95%. Altrimenti il satellite resta nell&apos;ETF mondiale.
      </p>
      <p>
        {promo.scelta ? (
          <b>Strategia promossa: {names[promo.scelta] ?? promo.scelta}.</b>
        ) : (
          <b>Nessuna strategia promossa per ora.</b>
        )}
      </p>
      <Warnings items={promo.avvisi} title="Tarature mancanti" />
      <table className="small">
        <thead>
          <tr>
            <th>Strategia</th>
            <th>Prova</th>
            <th>Esito</th>
            <th>Dettaglio</th>
          </tr>
        </thead>
        <tbody>
          {promo.verdetti.flatMap((v) =>
            v.controlli.map((c, i) => (
              <tr key={`${v.strategia}-${i}`}>
                <td>{i === 0 ? names[v.strategia] ?? v.strategia : ""}</td>
                <td>{c.prova}</td>
                <td className={c.superata === false ? "warn-text" : ""}>{mark(c.superata)}</td>
                <td className="muted">{c.dettaglio}</td>
              </tr>
            )),
          )}
        </tbody>
      </table>
    </div>
  );
}

function Products({ ov }: { ov: ModesOverview }) {
  return (
    <div className="card">
      <h2>I prodotti delle quote fisse</h2>
      <table className="small">
        <thead>
          <tr>
            <th>Quota</th>
            <th>Prodotto</th>
            <th>Codice e ISIN</th>
            <th>Costo annuo</th>
            <th>Tasse</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(ov.prodotti).map(([k, p]) => (
            <tr key={k}>
              <td>{SLEEVES[k] ?? k}</td>
              <td>
                {p.nome}
                <div className="muted">{p.nota_dati}</div>
              </td>
              <td>
                {p.codice}
                <div className="muted">{p.isin}</div>
              </td>
              <td>{pct(p.ter, 2)}</td>
              <td className="muted">{p.fiscale}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">Dati verificati il {ov.verificato}: ricontrolla costi e documento KID prima di comprare.</p>
    </div>
  );
}

export default function Inizia() {
  const [reload, setReload] = useState(0);
  const ov = useLoad(() => api.modes(), [reload]);
  const [profile, setProfile] = useState<InvestorProfile>(DEFAULT_PROFILE);
  const [sug, setSug] = useState<ModeSuggestion | null>(null);
  const [plan, setPlan] = useState<ModePlan | null>(null);
  const [positions, setPositions] = useState<Record<string, ModeHolding>>({});
  const [commission, setCommission] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const saved = ov.data?.salvato ?? null;

  useEffect(() => {
    if (!saved) return;
    setProfile(saved.profilo);
    setPositions(saved.posizioni);
    setCommission(saved.commissione_eur);
    api
      .modesPlan()
      .then(setPlan)
      .catch((e: Error) => setErr(e.message));
  }, [saved]);

  const ask = () => {
    setErr(null);
    setBusy(true);
    api
      .modesSuggest(profile)
      .then(setSug)
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };
  const save = (modalita: ModeKey) => {
    setErr(null);
    setBusy(true);
    api
      .modesSave({ profilo: profile, modalita, posizioni: positions, commissione_eur: commission })
      .then(() => setReload((x) => x + 1))
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };

  const data = ov.data;
  const names = data ? (Object.fromEntries(ORDER.map((k) => [k, data.modalita[k].nome])) as Record<ModeKey, string>) : null;
  return (
    <>
      <h1>Inizia qui</h1>
      <p>
        Rispondi a cinque domande: la piattaforma ti indica una delle cinque modalita&apos;, con dietro i metodi che hanno superato le
        prove, e ogni mese ti dice esattamente quali ordini fare.
      </p>
      <ErrorNote error={ov.error ?? err} />
      {data && names ? (
        <>
          <Questions p={profile} setP={setProfile} tempi={data.tempi} onAsk={ask} busy={busy} />
          {sug ? <SuggestionView s={sug} names={names} /> : null}
          <div className="card">
            <h2>Le cinque modalita&apos;</h2>
            <ModeCards ov={data} chosen={saved?.modalita ?? null} recommended={sug?.consigliata ?? null} onChoose={save} />
          </div>
          {plan && saved ? (
            <PlanView
              plan={plan}
              positions={positions}
              setPositions={setPositions}
              commission={commission}
              setCommission={setCommission}
              onSave={() => save(saved.modalita)}
              busy={busy}
            />
          ) : (
            <p className="small muted">Scegli una modalita&apos; per vedere cosa fare questo mese.</p>
          )}
          <Checks promo={data.promozione} names={data.nomi_strategie} />
          <Products ov={data} />
          <p className="small muted">{data.avvertenza}</p>
        </>
      ) : null}
    </>
  );
}
