"use client";

import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api, type AiUsageBucket } from "@/lib/api";
import { pct } from "@/lib/format";

function usd(x: number | null | undefined, d = 2): string {
  return x == null ? "-" : `${x.toFixed(d)} $`;
}

function tokens(x: number): string {
  return x >= 1_000_000 ? `${(x / 1_000_000).toFixed(1)} M` : x >= 1000 ? `${(x / 1000).toFixed(0)} k` : String(x);
}

const LEVEL: Record<string, { text: string; color: string }> = {
  ok: { text: "nel limite", color: "#2e7d32" },
  attenzione: { text: "oltre l'80% del limite", color: "#e65100" },
  superato: { text: "limite raggiunto: le chiamate si fermano", color: "#c62828" },
};

function Table({ rows, first }: { rows: AiUsageBucket[]; first: string }) {
  if (!rows.length) return <p className="small muted">Nessuna chiamata registrata.</p>;
  return (
    <table className="small">
      <thead>
        <tr>
          <th>{first}</th>
          <th style={{ textAlign: "right" }}>Chiamate</th>
          <th style={{ textAlign: "right" }}>Costo</th>
          <th style={{ textAlign: "right" }}>Per chiamata</th>
          <th style={{ textAlign: "right" }}>Token in / out</th>
          <th style={{ textAlign: "right" }}>Dalla cache</th>
          <th style={{ textAlign: "right" }}>In blocco</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((b) => (
          <tr key={b.key}>
            <td>{b.label}</td>
            <td style={{ textAlign: "right" }}>{b.calls}</td>
            <td style={{ textAlign: "right" }}>{usd(b.cost_usd)}</td>
            <td style={{ textAlign: "right" }}>{usd(b.cost_per_call_usd, 4)}</td>
            <td style={{ textAlign: "right" }}>
              {tokens(b.input_tokens + b.cache_read_tokens + b.cache_write_tokens)} / {tokens(b.output_tokens)}
            </td>
            <td style={{ textAlign: "right" }}>{b.cache_share == null ? "-" : pct(b.cache_share, 0)}</td>
            <td style={{ textAlign: "right" }}>{b.batch_share == null ? "-" : pct(b.batch_share, 0)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function ConsumoAi() {
  const u = useLoad(() => api.aiUsage(), []);
  const d = u.data;
  const lv = d ? LEVEL[d.limite.level] : null;
  return (
    <>
      <h1>Consumo AI</h1>
      <p className="muted">
        Quanto costa ogni funzione che usa Claude, quanti token legge dalla cache (meno cari) e quanti lavori vanno in
        blocco (meta&apos; prezzo). All&apos;80% del limite mensile arriva un avviso su Telegram.
      </p>
      <ErrorNote error={u.error} />
      {d ? (
        <>
          <div className="tiles">
            <Tile
              k="Speso questo mese"
              v={usd(d.limite.spent_usd)}
              sub={`su ${usd(d.limite.budget_usd)} (${d.limite.share == null ? "-" : pct(d.limite.share, 0)})`}
            />
            <Tile
              k="Proiezione a fine mese"
              v={usd(d.limite.projected_usd)}
              sub={`al ritmo dei primi ${d.limite.days_elapsed} giorni su ${d.limite.days_in_month}`}
            />
            <Tile k="Stato" v={<span style={{ color: lv?.color }}>{lv?.text}</span>} />
            <Tile
              k="Dalla cache"
              v={d.mese.totale.cache_share == null ? "-" : pct(d.mese.totale.cache_share, 0)}
              sub="dei token di ingresso del mese"
            />
          </div>
          <div className="card">
            <h2>Mese in corso per funzione</h2>
            <Table rows={d.mese.per_funzione} first="Funzione" />
          </div>
          <div className="card">
            <h2>Mese in corso per modello</h2>
            <Table rows={d.mese.per_modello} first="Modello" />
            <p className="small muted">
              Modelli in uso: abituale {d.modelli.abituale}, approfondito {d.modelli.approfondito}, notizie{" "}
              {d.modelli.notizie}.
            </p>
          </div>
          {d.mese_scorso && (
            <div className="card">
              <h2>Bilancio del mese scorso ({d.mese_scorso.month})</h2>
              {d.mese_scorso.calls === 0 ? (
                <p className="small muted">Nessuna chiamata a Claude nel mese scorso.</p>
              ) : (
                <>
                  <p className="small">
                    Spesi {usd(d.mese_scorso.total_usd)} su {usd(d.mese_scorso.budget_usd)}
                    {d.mese_scorso.share != null ? ` (${pct(d.mese_scorso.share, 0)})` : ""} in{" "}
                    {d.mese_scorso.calls} chiamate; il mese prima {usd(d.mese_scorso.prev_total_usd)}. Il bilancio
                    arriva anche su Telegram nei primi giorni del mese.
                  </p>
                  <table>
                    <thead>
                      <tr>
                        <th>Funzione</th>
                        <th>Chiamate</th>
                        <th>Costo</th>
                        <th>Per chiamata</th>
                        <th>Mese prima</th>
                        <th>Variazione</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.mese_scorso.lines.map((l) => (
                        <tr key={l.key}>
                          <td>{l.label}</td>
                          <td>{l.calls}</td>
                          <td>{usd(l.cost_usd)}</td>
                          <td>{usd(l.cost_per_call_usd, 4)}</td>
                          <td>{usd(l.prev_cost_usd)}</td>
                          <td>{l.change == null ? "-" : pct(l.change, 0)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <h3>Consigli</h3>
                  {d.mese_scorso.advice.length === 0 ? (
                    <p className="small muted">Nessuno: l&apos;uso è in linea con le regole di risparmio.</p>
                  ) : (
                    <ul className="small">
                      {d.mese_scorso.advice.map((a) => (
                        <li key={a}>{a}</li>
                      ))}
                    </ul>
                  )}
                </>
              )}
            </div>
          )}
          {d.riduzione && (
            <div className="card">
              <h2>Riduzione automatica vicino al limite</h2>
              {d.riduzione.spenta ? (
                <p className="small muted">Spenta (IIP_AI_DOWNGRADE_SHARE pari o sopra 1).</p>
              ) : (
                <>
                  <p className="small">
                    {d.riduzione.attiva ? (
                      <strong style={{ color: "#e65100" }}>Attiva ora.</strong>
                    ) : (
                      <span>Non attiva.</span>
                    )}{" "}
                    Oltre il {pct(d.riduzione.soglia, 0)} del limite
                    {d.riduzione.da_usd != null ? ` (${usd(d.riduzione.da_usd)})` : ""} i lavori automatici
                    usano il modello di un gradino più economico. Le richieste fatte con un pulsante non cambiano.
                  </p>
                  <table>
                    <thead>
                      <tr>
                        <th>Lavoro</th>
                        <th>Modello normale</th>
                        <th>Modello adesso</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.riduzione.modelli.map((m) => (
                        <tr key={m.lavoro}>
                          <td>{m.lavoro === "commenti" ? "Commenti alle schede in blocco" : "Report settimanale"}</td>
                          <td>{m.normale}</td>
                          <td>{m.ora}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              )}
            </div>
          )}
          <div className="card">
            <h2>Ultimi mesi</h2>
            <Table rows={d.per_mese} first="Mese" />
          </div>
          <div className="card">
            <h2>Come si risparmia</h2>
            <ul className="small">
              {d.regole.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </div>
        </>
      ) : null}
    </>
  );
}
