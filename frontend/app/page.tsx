"use client";

import Link from "next/link";
import { ErrorNote, useLoad } from "@/components/bits";
import AbsenceSummary from "@/components/AbsenceSummary";
import { useTr } from "@/components/LangProvider";
import FirstRunGuide from "@/components/FirstRunGuide";
import { GeneralList } from "@/components/GeneralList";
import type { HistoricalUniverse, WatchItem } from "@/lib/api";
import { api } from "@/lib/api";
import { dateTime, num } from "@/lib/format";

const MODEL_LABEL: Record<string, string> = { dcf_fcff: "Valutazione DCF", multiples: "Multipli" };

export default function Home() {
  const tr = useTr();
  const wl = useLoad(() => api.watchlist(), []);
  const ai = useLoad(() => api.aiStatus(), []);
  const runs = useLoad(() => api.calcRuns({ limit: 8 }), []);
  const hist = useLoad(() => api.historicalUniverse(), []);
  const general = useLoad(() => api.generalList(), []);
  const refresh = () => {
    general.reload();
    wl.reload();
  };
  const all = wl.data ?? [];
  const kind = (w: WatchItem) => w.tipo ?? (w.valutabile ? "titolo" : "indice");
  const stocks = all.filter((w) => kind(w) === "titolo");
  const etfs = all.filter((w) => kind(w) === "etf");
  const indices = all.filter((w) => kind(w) === "indice");
  return (
    <>
      <h1>{tr("Titoli, ETF e indici seguiti", "Followed stocks, ETFs and indices")}</h1>
      <p className="muted">
        {tr(
          "Elenco dalla watchlist (config/watchlist.json, più quelli aggiunti con la stella dall'elenco generale in fondo), diviso in tre sezioni. I titoli con l'emittente indicato si possono valutare; ETF e indici servono per confronti e per i soldi non usati dai segnali.",
          "List from the watchlist (config/watchlist.json, plus those added with the star from the general list below), in three sections. Stocks with a known issuer can be valued; ETFs and indices are used for comparisons and for money not used by the signals.",
        )}
      </p>
      <ErrorNote error={wl.error} />
      <FirstRunGuide />
      <AbsenceSummary />
      {ai.data?.key_days_left != null && ai.data.key_days_left <= 30 ? (
        <div className="card">
          <strong>
            {ai.data.key_days_left <= 0
              ? tr(
                  `La chiave API di Claude è scaduta il ${ai.data.key_expires}.`,
                  `The Claude API key expired on ${ai.data.key_expires}.`,
                )
              : tr(
                  `La chiave API di Claude scade tra ${ai.data.key_days_left} giorni (${ai.data.key_expires}).`,
                  `The Claude API key expires in ${ai.data.key_days_left} days (${ai.data.key_expires}).`,
                )}
          </strong>{" "}
          {tr(
            "Creane una nuova nella Claude Console, mettila nel file .env (IIP_ANTHROPIC_API_KEY, con la nuova scadenza in IIP_AI_KEY_EXPIRES) e lancia aggiorna.bat.",
            "Create a new one in the Claude Console, put it in the .env file (IIP_ANTHROPIC_API_KEY, with the new expiry in IIP_AI_KEY_EXPIRES) and run aggiorna.bat.",
          )}
        </div>
      ) : null}
      <div className="card">
        <h2>
          {tr("Titoli", "Stocks")} ({stocks.length})
        </h2>
        <table>
          <thead>
            <tr>
              <th>{tr("Titolo", "Stock")}</th>
              <th>{tr("Settore", "Sector")}</th>
              <th>{tr("Valuta", "Currency")}</th>
              <th>{tr("Fonti dei prezzi", "Price sources")}</th>
              <th>{tr("Indice per il beta", "Beta index")}</th>
              <th>{tr("Valutazione", "Valuation")}</th>
            </tr>
          </thead>
          <tbody>
            {stocks.map((w) => (
              <tr key={w.id}>
                <td>
                  <Link href={`/titolo/${encodeURIComponent(w.id)}`}>
                    <strong>{w.id}</strong>
                  </Link>
                </td>
                <td className="small">{w.settore ?? <span className="muted">-</span>}</td>
                <td>{w.currency}</td>
                <td className="small">{w.sources.join(", ")}</td>
                <td>{w.benchmark ?? <span className="muted">-</span>}</td>
                <td className="small">
                  {w.valutabile ? (
                    tr("bilanci, DCF", "financials, DCF") + (w.peers.length ? tr(", multipli", ", multiples") : "")
                  ) : (
                    <span className="muted">{tr("solo prezzi", "prices only")}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {wl.loading ? <p className="muted small">{tr("Caricamento...", "Loading...")}</p> : null}
      </div>
      <div className="card">
        <h2>ETF ({etfs.length})</h2>
        <p className="small muted">
          {tr(
            "Candidati del modello per i soldi non usati: se ne scaricano i prezzi, non si valutano.",
            "Candidates of the model for money not in use: prices are downloaded, they are not valued.",
          )}
        </p>
        <OtherTable rows={etfs} index={false} />
      </div>
      <div className="card">
        <h2>
          {tr("Indici di riferimento", "Benchmark indices")} ({indices.length})
        </h2>
        <p className="small muted">
          {tr(
            "Seguiti tramite il loro ETF: indice per il beta dei titoli e termine di confronto delle simulazioni.",
            "Followed through their ETF: index for the stocks' beta and yardstick for the simulations.",
          )}
        </p>
        <OtherTable rows={indices} index />
      </div>
      <div className="card">
        <h2>{tr("Titoli, indici ed ETF generali", "All stocks, indices and ETFs")}</h2>
        <p className="small muted">
          {tr(
            "Tutto ciò che la piattaforma conosce: la watchlist e i titoli ed ETF scaricati per la taratura (universo storico). Quelli fuori dalla watchlist servono solo a rigiocare il passato: con la stella ☆ li aggiungi alla watchlist e da quella sera vengono aggiornati, valutati e hanno la loro pagina.",
            "Everything the platform knows: the watchlist and the stocks and ETFs downloaded for calibration (historical universe). Those outside the watchlist only replay the past: the ☆ star adds them to the watchlist, and from that night they are updated, valued and get their page.",
          )}
        </p>
        <ErrorNote error={hist.error} />
        {hist.data ? <HistoricalSummary data={hist.data} /> : null}
        <GeneralList items={general.data?.strumenti ?? null} error={general.error} onChange={refresh} />
      </div>
      <div className="grid2">
        <div className="card">
          <h2>{tr("Analista AI", "AI analyst")}</h2>
          <ErrorNote error={ai.error} />
          {ai.data ? (
            ai.data.configured ? (
              <p>
                Acceso, modello {ai.data.model}. Spesa di questo mese: <strong>{num(ai.data.spent_this_month_usd, 2)} $</strong> su un
                limite di {num(ai.data.monthly_budget_usd, 2)} $.
                {ai.data.key_expires ? (
                  <>
                    {" "}
                    La chiave scade il {ai.data.key_expires}
                    {ai.data.key_days_left != null ? ` (tra ${ai.data.key_days_left} giorni)` : ""}.
                  </>
                ) : null}
              </p>
            ) : (
              <p>Spento: manca la chiave dell&apos;API di Claude nel file .env (vedi docs/ANALISTA-AI.md).</p>
            )
          ) : null}
        </div>
        <div className="card">
          <h2>{tr("Ultimi calcoli", "Latest calculations")}</h2>
          <ErrorNote error={runs.error} />
          <ul className="plain small">
            {(runs.data ?? []).map((r) => (
              <li key={r.id}>
                <Link href={`/calcoli/${r.id}`}>
                  n. {r.id} · {MODEL_LABEL[r.model_name] ?? r.model_name} · {r.instrument}
                </Link>{" "}
                <span className="muted">{dateTime(r.started_at)}</span>
              </li>
            ))}
          </ul>
          {runs.data && !runs.data.length ? <p className="muted small">{tr("Nessun calcolo ancora.", "No calculations yet.")}</p> : null}
        </div>
      </div>
    </>
  );
}

function OtherTable({ rows, index }: { rows: WatchItem[]; index: boolean }) {
  const tr = useTr();
  if (!rows.length) return <p className="muted small">{tr("Nessuno.", "None.")}</p>;
  return (
    <table>
      <thead>
        <tr>
          <th>{index ? tr("Indice (ETF)", "Index (ETF)") : "ETF"}</th>
          <th>{tr("Cosa segue", "Tracks")}</th>
          <th>{tr("Area", "Region")}</th>
          <th>{tr("Valuta", "Currency")}</th>
          <th>{tr("Fonti dei prezzi", "Price sources")}</th>
          <th>{tr("Usato per", "Used for")}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((w) => {
          const uses = [
            w.titoli_collegati ? tr(`beta di ${w.titoli_collegati} titoli`, `beta of ${w.titoli_collegati} stocks`) : null,
            w.in_modello_etf ? tr("modello ETF", "ETF model") : null,
            index ? tr("confronti", "comparisons") : null,
          ].filter(Boolean);
          return (
            <tr key={w.id}>
              <td>
                <Link href={`/titolo/${encodeURIComponent(w.id)}`}>
                  <strong>{w.id}</strong>
                </Link>
              </td>
              <td className="small">{w.nome ?? <span className="muted">-</span>}</td>
              <td className="small">{w.paese ?? <span className="muted">-</span>}</td>
              <td>{w.currency}</td>
              <td className="small">{w.sources.join(", ")}</td>
              <td className="small">{uses.join(", ") || <span className="muted">-</span>}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

const STATUS_LABEL: Record<string, string> = {
  pronto: "pronto",
  watchlist: "gia' in watchlist",
  da_fare: "da fare",
  senza_prezzi: "senza prezzi",
  senza_cik: "emittente non trovato",
  senza_bilanci: "senza bilanci",
};

function HistoricalSummary({ data }: { data: HistoricalUniverse }) {
  if (!data.pronto) {
    return (
      <p className="small muted">
        Universo storico non ancora scaricato: si crea con <code>docker compose run --rm worker iip universo-storico</code>
        e allora i suoi titoli compaiono qui.
      </p>
    );
  }
  const counts: Record<string, number> = {};
  for (const t of data.titoli) counts[t.stato] = (counts[t.stato] ?? 0) + 1;
  const order = ["pronto", "watchlist", "da_fare", "senza_prezzi", "senza_cik", "senza_bilanci"];
  return (
    <p className="small">
      Universo storico: {data.titoli.length} titoli scelti a caso tra quelli nell&apos;S&amp;P 500 dal {data.dal} (anche
      usciti o falliti) e {data.etf.length} ETF; elenco dei componenti al {data.elenco_aggiornato_al ?? "-"}. Titoli:{" "}
      {order
        .filter((k) => counts[k])
        .map((k) => `${STATUS_LABEL[k]} ${counts[k]}`)
        .join(" · ")}
      .
    </p>
  );
}
