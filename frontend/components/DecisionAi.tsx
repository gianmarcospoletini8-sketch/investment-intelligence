"use client";

import { useEffect, useState } from "react";
import { Statement } from "@/components/AnalystPanel";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type Affermazione, type AiComment, type AiTextOutput, type Evidence, type Trial } from "@/lib/api";
import { dateTime, num } from "@/lib/format";

const COMMENT_SECTIONS: [string, string][] = [
  ["sintesi", "In sintesi"],
  ["perche", "Perché questo giudizio"],
  ["rischi", "Rischi"],
  ["da_controllare", "Cosa lo cambierebbe"],
];
const DEVIL_SECTIONS: [string, string][] = [
  ["tesi_contraria", "Il caso contrario"],
  ["premortem", "Pre-mortem: tra un anno è andata male perché..."],
  ["segnali_di_allarme", "Segnali di allarme"],
  ["domande", "Domande prima di decidere"],
];
const STATUS: Record<AiComment["stato"], { cls: string; text: string }> = {
  validated: { cls: "ok", text: "Validato: ogni numero corrisponde a un dato o calcolo salvato." },
  partial: { cls: "", text: "Validato in parte: il validatore ha tolto le frasi con numeri non verificabili." },
  refused: { cls: "error", text: "Claude ha rifiutato la richiesta." },
  error: { cls: "error", text: "Errore nella richiesta a Claude." },
};

const ACTION_CLASS: Record<string, string> = {
  "Compra a scaglioni": "compra",
  Verifica: "verifica",
  "Non comprare": "non_comprare",
  "Vendi o riduci": "vendi",
  "Non valutabile": "non_valutabile",
};

export function AiText({
  out,
  evidence,
  sections,
  capped,
}: {
  out: AiTextOutput;
  evidence: Evidence[];
  sections: [string, string][];
  capped?: string | null;
}) {
  const ev = new Map(evidence.map((e) => [e.id, e]));
  const why = out.motivazione_confidenza as Affermazione | undefined;
  const conclusion = out.conclusione as Affermazione | undefined;
  return (
    <div>
      {sections.map(([key, title]) => {
        const items = (out[key] as Affermazione[] | undefined) ?? [];
        return items.length ? (
          <div key={key}>
            <h4>{title}</h4>
            <ul className="plain">
              {items.map((s, i) => (
                <Statement key={i} a={s} ev={ev} />
              ))}
            </ul>
          </div>
        ) : null;
      })}
      <p className="small">
        Confidenza: <span className="conf">{String(out.confidenza)}</span>
      </p>
      {why ? (
        <ul className="plain">
          <Statement a={why} ev={ev} />
        </ul>
      ) : null}
      {out.verdetto ? (
        <div className="verdict">
          <div className="verdict-label">Giudizio finale: {String(out.verdetto)}</div>
          {out.azione ? (
            <div style={{ margin: "4px 0" }}>
              Azione: <span className={`action action-${ACTION_CLASS[String(out.azione)] ?? "non_valutabile"}`}>{String(out.azione)}</span>
              {capped ? <div className="small muted">{capped}</div> : null}
            </div>
          ) : null}
          {conclusion ? (
            <ul className="plain">
              <Statement a={conclusion} ev={ev} />
            </ul>
          ) : null}
          <div className="small muted">
            Decisione secondo le regole della piattaforma (Claude puo' solo confermarla o essere piu' prudente): strumento
            personale di ricerca, non consulenza finanziaria.
          </div>
        </div>
      ) : null}
    </div>
  );
}

function CommentBlock({ c, sections }: { c: AiComment; sections: [string, string][] }) {
  const st = STATUS[c.stato];
  return (
    <div>
      <div className={`notice ${st.cls}`}>
        {st.text}
        {c.validazione?.error ? ` ${c.validazione.error}` : ""}
        <div className="small muted">
          {dateTime(c.creato)} · dati del {c.dati_del?.slice(0, 10)} · {c.modello} ·{" "}
          {c.modo === "blocco" ? "invio settimanale in blocco" : "richiesta immediata"} · costo stimato{" "}
          {num(c.costo_usd, 3)} $
          {c.token.cache_letti ? ` · ${c.token.cache_letti} token riletti dalla cache` : ""}
          {c.riusato ? " · dati invariati: commento riusato senza chiamare Claude" : ""}
        </div>
      </div>
      {c.output ? <AiText out={c.output} evidence={c.evidenze} sections={sections} capped={c.validazione?.action_capped} /> : null}
      {c.validazione?.final?.violations.length ? (
        <details className="small">
          <summary>Cosa ha tolto il validatore</summary>
          <ul>
            {c.validazione.final.violations.map((v, i) => (
              <li key={i}>
                {v.where}: {v.rule} ({v.detail})
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}

/** Commento di Claude alla scheda e avvocato del diavolo, nella pagina del titolo. */
export default function DecisionAiPanel({ id, evaluable }: { id: string; evaluable: boolean }) {
  const status = useLoad(() => api.aiStatus(), []);
  const data = useLoad(() => api.instrumentAi(id), [id]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deep, setDeep] = useState(false);
  const [reused, setReused] = useState(false);

  async function run(kind: "commento" | "avvocato") {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "commento") {
        const c = await api.aiComment(id);
        setReused(!!c.riusato);
      } else {
        await api.aiDevil(id, deep);
      }
      data.reload();
      status.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const s = status.data;
  const d = data.data;
  const off = !s?.configured || !evaluable;
  return (
    <div>
      {s && !s.configured ? (
        <div className="notice">Serve la chiave dell&apos;API di Claude nel file .env.</div>
      ) : null}
      {!evaluable ? (
        <p className="small muted">La scheda non è valutabile: non c&apos;è nulla da commentare.</p>
      ) : null}
      <div className="actions">
        <button onClick={() => run("commento")} disabled={!!busy || off}>
          {busy === "commento" ? "Claude sta scrivendo..." : "Commenta la scheda"}
        </button>
        <button onClick={() => run("avvocato")} disabled={!!busy || off}>
          {busy === "avvocato" ? "Claude sta scrivendo..." : "Avvocato del diavolo"}
        </button>
        <label className="small">
          <input type="checkbox" checked={deep} onChange={(e) => setDeep(e.target.checked)} /> approfondito (Opus,
          circa 0,20 $)
        </label>
        {s ? (
          <span className="small muted">
            Spesa del mese {num(s.spent_this_month_usd, 2)} $ su {num(s.monthly_budget_usd, 2)} $
          </span>
        ) : null}
      </div>
      <ErrorNote error={error ?? data.error} />
      <h3>Commento</h3>
      {d?.commento ? (
        <>
          {d.commento_aggiornato === false ? (
            <p className="small muted">
              La scheda è cambiata dopo questo commento: &quot;Commenta la scheda&quot; lo aggiorna.
            </p>
          ) : null}
          <CommentBlock c={{ ...d.commento, riusato: reused }} sections={COMMENT_SECTIONS} />
        </>
      ) : (
        <p className="small muted">
          Nessun commento ancora. Ogni venerdì notte Claude commenta in blocco le schede cambiate (metà prezzo).
        </p>
      )}
      <h3>Avvocato del diavolo</h3>
      {d?.avvocato ? (
        <CommentBlock c={d.avvocato} sections={DEVIL_SECTIONS} />
      ) : (
        <p className="small muted">
          Il caso contro il giudizio della scheda e un pre-mortem: perché, tra un anno, la decisione potrebbe essersi
          rivelata sbagliata. Se hai scritto una tesi nel diario, Claude la mette alla prova.
        </p>
      )}
    </div>
  );
}

/** Prova alla cieca dei modelli: voti senza sapere chi ha scritto cosa. */
export function TrialView() {
  const [reveal, setReveal] = useState(false);
  const t = useLoad(() => api.aiTrial(reveal), [reveal]);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const data: Trial | null = t.data;

  useEffect(() => {
    if (!data?.in_corso) return;
    const h = setInterval(t.reload, 10_000);
    return () => clearInterval(h);
  }, [data?.in_corso, t.reload]);

  async function start() {
    setStarting(true);
    setError(null);
    try {
      await api.aiTrialStart(10);
      t.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setStarting(false);
    }
  }

  async function rate(id: number, voto: number) {
    try {
      await api.aiTrialRate(id, voto);
      t.reload();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div>
      <div className="actions">
        <button onClick={start} disabled={starting || !!data?.in_corso}>
          {data?.in_corso ? "Prova in corso (alcuni minuti)..." : "Avvia una nuova prova su 10 titoli"}
        </button>
        <span className="small muted">Costo una tantum stimato: circa 1-3 $, dentro il limite mensile.</span>
      </div>
      <ErrorNote error={error ?? t.error ?? data?.errore ?? null} />
      {data && data.prova === null && !data.in_corso ? (
        <p className="muted">Nessuna prova ancora.</p>
      ) : null}
      {data?.prova ? (
        <>
          <p className="small muted">
            Prova n. {data.prova} del {dateTime(data.creata ?? "")}. Per ogni titolo, tre testi scritti da Haiku, Sonnet
            e Opus sugli stessi dati, in ordine casuale. Dai un voto da 1 (inutile) a 5 (ottimo): i modelli si vedono quando
            hai votato tutto.{" "}
            {!data.visibile ? (
              <a href="#" onClick={(e) => (e.preventDefault(), setReveal(true))}>
                Mostra i modelli comunque
              </a>
            ) : null}
          </p>
          {data.visibile && data.modelli ? (
            <table className="small">
              <thead>
                <tr>
                  <th>Modello</th>
                  <th>Voto medio</th>
                  <th>Frasi tolte dal validatore</th>
                  <th>Errori di natura</th>
                  <th>Falliti</th>
                  <th>Token medi (ingresso / uscita)</th>
                  <th>Costo medio a testo</th>
                  <th>Stima al mese per titolo (settimanale, in blocco)</th>
                </tr>
              </thead>
              <tbody>
                {data.modelli.map((m) => (
                  <tr key={m.id_modello}>
                    <td>{m.modello}</td>
                    <td>{m.voto_medio === null ? "n.d." : num(m.voto_medio, 1)}</td>
                    <td>
                      {m.frasi_tolte} su {m.frasi_controllate}
                    </td>
                    <td>{m.errori_di_natura}</td>
                    <td>{m.falliti}</td>
                    <td>
                      {m.token_ingresso_medi} / {m.token_uscita_medi}
                    </td>
                    <td>{num(m.costo_medio_usd, 3)} $</td>
                    <td>{num(m.stima_mese_per_titolo_usd, 3)} $</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
          {data.titoli?.map((ti) => (
            <section key={ti.titolo} className="card">
              <h3>{ti.titolo}</h3>
              <div className="grid3">
                {ti.testi.map((x) => (
                  <div key={x.id} className="trial-text">
                    <h4>
                      Testo {x.etichetta}
                      {x.modello ? ` · ${x.modello}` : ""}
                    </h4>
                    {x.output ? (
                      <AiText out={x.output} evidence={ti.evidenze} sections={COMMENT_SECTIONS} />
                    ) : (
                      <p className="small muted">Nessun testo ({x.stato}).</p>
                    )}
                    {x.output ? (
                      <div className="actions">
                        {[1, 2, 3, 4, 5].map((v) => (
                          <button
                            key={v}
                            className={x.voto === v ? "" : "secondary"}
                            onClick={() => rate(x.id, v)}
                            aria-label={`voto ${v}`}
                          >
                            {v}
                          </button>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            </section>
          ))}
        </>
      ) : null}
    </div>
  );
}
