"use client";

import { ErrorNote, useLoad } from "@/components/bits";
import { UcitsList } from "@/components/UcitsList";
import { api, type UcitsPair } from "@/lib/api";
import { num, pct } from "@/lib/format";

const FISCALE: Record<string, string> = {
  etf_armonizzato: "ETF armonizzato: guadagni redditi di capitale (26%), non compensabili",
  etc_etn: "ETC: guadagni e perdite redditi diversi, compensabili",
};

function signed(x: number | null | undefined, d = 2): string {
  if (x == null) return "-";
  return `${x > 0 ? "+" : ""}${pct(x, d)}`;
}

function Pair({ p }: { p: UcitsPair }) {
  const c = p.confronto;
  return (
    <div className="card">
      <h2>
        {p.usa} → {p.nome}
      </h2>
      <p className="small">
        ISIN {p.isin} · indice {p.indice} · costo annuo (TER) {pct(p.ter, 2)} · replica {p.replica} · dividendi{" "}
        {p.dividendi} · dal {p.dal}
        <br />
        Borsa Italiana: {p.borsa_italiana ?? "non quotato"} · Xetra: {p.xetra ?? "-"} ·{" "}
        {FISCALE[p.fiscale] ?? p.fiscale}
        {p.nota_fiscale ? ` · ${p.nota_fiscale}` : ""} ·{" "}
        <a href={p.fonte} target="_blank" rel="noreferrer">
          scheda
        </a>
      </p>
      {c ? (
        <>
          <div className="tiles">
            <div className="tile">
              <div className="k">Differenza annua (europeo meno americano)</div>
              <div className="v">{signed(c.differenza_annua)}</div>
              <div className="small muted">
                {c.dal} - {c.al}, {c.mesi} mesi, in euro
              </div>
            </div>
            <div className="tile">
              <div className="k">Rendimento annuo</div>
              <div className="v">
                {pct(c.rendimento_annuo_europeo, 1)} contro {pct(c.rendimento_annuo_usa, 1)}
              </div>
              <div className="small muted">europeo contro americano</div>
            </div>
            <div className="tile">
              <div className="k">Scarto di inseguimento</div>
              <div className="v">{pct(c.scarto_di_inseguimento, 2)}</div>
              <div className="small muted">correlazione {num(c.correlazione, 3)}</div>
            </div>
          </div>
          <table className="small">
            <thead>
              <tr>
                <th>Anno</th>
                <th style={{ textAlign: "right" }}>{p.usa}</th>
                <th style={{ textAlign: "right" }}>{p.ucits}</th>
                <th style={{ textAlign: "right" }}>Differenza</th>
                <th style={{ textAlign: "right" }}>Mesi</th>
              </tr>
            </thead>
            <tbody>
              {c.per_anno.map((y) => (
                <tr key={y.anno}>
                  <td>{y.anno}</td>
                  <td style={{ textAlign: "right" }}>{signed(y.usa, 1)}</td>
                  <td style={{ textAlign: "right" }}>{signed(y.europeo, 1)}</td>
                  <td style={{ textAlign: "right" }}>{signed(y.differenza)}</td>
                  <td style={{ textAlign: "right" }}>{y.mesi}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : (
        <p className="muted small">Confronto non disponibile: {p.motivo ?? "dati mancanti"}.</p>
      )}
    </div>
  );
}

export default function UcitsPage() {
  const { data, error, loading } = useLoad(() => api.ucits(), []);
  return (
    <>
      <h1>ETF europei</h1>
      <UcitsList />
      <h2>Equivalenti degli ETF americani</h2>
      <p className="muted">
        Per ogni ETF americano usato nei test, il fondo acquistabile in Italia che segue lo stesso indice e quanto ha
        reso di diverso nel passato.
      </p>
      <ErrorNote error={error} />
      {loading ? <p className="muted">Caricamento...</p> : null}
      {data ? (
        <>
          {data.coppie.map((p) => (
            <Pair key={`${p.usa}-${p.ucits}`} p={p} />
          ))}
          <p className="small muted">
            {data.avvertenza} Dati dei fondi verificati il {data.verificato ?? "-"}.
          </p>
        </>
      ) : null}
    </>
  );
}
