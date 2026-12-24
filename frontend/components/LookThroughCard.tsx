"use client";

import { useState } from "react";
import { ErrorNote } from "@/components/bits";
import { api, type LookThrough, type LookThroughShare } from "@/lib/api";
import { num, pct } from "@/lib/format";

interface Row {
  id: string;
  valore: string;
  csv: string | null;
  file: string | null;
}

const empty = (): Row => ({ id: "", valore: "", csv: null, file: null });

function Shares({ title, rows }: { title: string; rows: LookThroughShare[] }) {
  return (
    <div>
      <h3>{title}</h3>
      <table>
        <tbody>
          {rows.map((r) => (
            <tr key={r.nome}>
              <td>{r.nome}</td>
              <td>{pct(r.peso)}</td>
              <td>{num(r.valore, 0)} EUR</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Radiografia del portafoglio (ADR 0135): apre gli ETF nei titoli che contengono, usando il
 * file della composizione scaricato dal sito dell'emittente. Il file non viene salvato. */
export default function LookThroughCard() {
  const [rows, setRows] = useState<Row[]>([empty(), empty()]);
  const [out, setOut] = useState<LookThrough | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const set = (i: number, patch: Partial<Row>) =>
    setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  const readFile = async (i: number, file: File | undefined) => {
    if (!file) return set(i, { csv: null, file: null });
    set(i, { csv: await file.text(), file: file.name });
  };

  const run = async () => {
    const posizioni = rows
      .filter((r) => r.id.trim() && Number(r.valore.replace(",", ".")) > 0)
      .map((r) => ({
        id: r.id.trim().toUpperCase(),
        valore: Number(r.valore.replace(",", ".")),
        composizione_csv: r.csv,
      }));
    if (!posizioni.length) {
      setError("Inserisci almeno una posizione con un valore in euro.");
      return;
    }
    setBusy(true);
    setError(null);
    setOut(null);
    try {
      setOut(await api.lookThrough(posizioni));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <h2>Radiografia del portafoglio</h2>
      <p className="small muted">
        Scrivi le tue posizioni (ticker e valore in euro). Per ogni ETF puoi
        aggiungere il file CSV della composizione scaricato dal sito
        dell&apos;emittente (per iShares: pagina del fondo, &quot;Scarica&quot;
        le partecipazioni), oppure un file con le colonne
        ticker;nome;settore;paese;peso. Il risultato mostra quali titoli
        possiedi davvero, in che settori e paesi, e quanto gli ETF si
        sovrappongono.
      </p>
      <table>
        <thead>
          <tr>
            <th>Ticker</th>
            <th>Valore (EUR)</th>
            <th>Composizione (solo ETF)</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td>
                <input
                  value={r.id}
                  placeholder="es. IWDA"
                  onChange={(e) => set(i, { id: e.target.value })}
                />
              </td>
              <td>
                <input
                  value={r.valore}
                  inputMode="decimal"
                  placeholder="es. 10000"
                  onChange={(e) => set(i, { valore: e.target.value })}
                />
              </td>
              <td>
                <input
                  type="file"
                  accept=".csv,text/csv,.txt"
                  onChange={(e) => void readFile(i, e.target.files?.[0])}
                />
                {r.file ? <span className="small muted"> {r.file}</span> : null}
              </td>
              <td>
                <button
                  type="button"
                  className="secondary"
                  disabled={rows.length <= 1}
                  onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}
                >
                  Togli
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        <button type="button" className="secondary" onClick={() => setRows((rs) => [...rs, empty()])}>
          Aggiungi riga
        </button>{" "}
        <button type="button" disabled={busy} onClick={() => void run()}>
          {busy ? "Calcolo..." : "Calcola la radiografia"}
        </button>
      </p>
      <ErrorNote error={error} />
      {out ? (
        <>
          {out.file.map((f) => (
            <p key={f.id} className="small">
              {f.id}: file {f.formato}, {f.righe} righe, pesi sommati{" "}
              {pct(f.somma_pesi)}
              {f.scartate.length ? `, ${f.scartate.length} righe scartate` : ""}
              .
            </p>
          ))}
          <p>
            Totale {num(out.totale, 0)} EUR in {out.numero_titoli} titoli. I
            primi 10 pesano {pct(out.primi_10)}; è come avere{" "}
            {out.titoli_equivalenti == null
              ? "n.d."
              : num(out.titoli_equivalenti, 0)}{" "}
            titoli di peso uguale.
            {out.non_attribuito > 0
              ? ` Non attribuiti a un titolo (liquidità o righe mancanti): ${num(out.non_attribuito, 0)} EUR.`
              : ""}
          </p>
          <h3>Titoli che possiedi davvero</h3>
          <table>
            <thead>
              <tr>
                <th>Ticker</th>
                <th>Nome</th>
                <th>Peso</th>
                <th>Valore</th>
                <th>Tramite</th>
              </tr>
            </thead>
            <tbody>
              {out.titoli.map((t) => (
                <tr key={t.ticker}>
                  <td>{t.ticker}</td>
                  <td>{t.nome || "-"}</td>
                  <td>{pct(t.peso, 2)}</td>
                  <td>{num(t.valore, 0)} EUR</td>
                  <td className="small">{t.via.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="grid2">
            <Shares title="Settori" rows={out.settori} />
            <Shares title="Paesi" rows={out.paesi} />
          </div>
          {out.sovrapposizioni.length ? (
            <>
              <h3>Sovrapposizione tra ETF</h3>
              <table>
                <thead>
                  <tr>
                    <th>ETF</th>
                    <th>Titoli in comune</th>
                    <th>Sovrapposizione</th>
                  </tr>
                </thead>
                <tbody>
                  {out.sovrapposizioni.map((o) => (
                    <tr key={o.a + o.b}>
                      <td>
                        {o.a} e {o.b}
                      </td>
                      <td>{o.titoli_comuni}</td>
                      <td>{pct(o.sovrapposizione)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : null}
          <p className="small muted">{out.nota}</p>
        </>
      ) : null}
    </div>
  );
}
