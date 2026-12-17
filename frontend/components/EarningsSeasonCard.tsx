"use client";

import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { pct } from "@/lib/format";

function p(x: number | null | undefined): string {
  return x == null ? "-" : pct(x);
}

/** Stagione delle trimestrali: utili e ricavi contro l'anno prima (ADR 0078). */
export default function EarningsSeasonCard() {
  const { data, error } = useLoad(() => api.earningsSeason(), []);
  if (error) return <ErrorNote error={error} />;
  if (!data) return null;
  const last = data.ultimo;
  if (!last) return <p className="muted">Non disponibile: {data.motivo}.</p>;
  return (
    <div>
      <p>
        <strong>
          Trimestre {last.trimestre}
          {last.in_corso ? " (stagione in corso)" : ""}
        </strong>
        : hanno depositato {last.riportati} società su {last.universo}.
      </p>
      <div className="tiles">
        <Tile
          k="Utile per azione sopra l'anno prima"
          v={p(last.quota_utile_in_crescita)}
          sub={`su ${last.confrontabili} confrontabili`}
        />
        <Tile
          k="Ricavi sopra l'anno prima"
          v={p(last.quota_ricavi_in_crescita)}
        />
        <Tile
          k="Crescita degli utili, tutte insieme"
          v={p(last.crescita_utili_aggregata)}
        />
        <Tile
          k="Crescita dei ricavi, tutte insieme"
          v={p(last.crescita_ricavi_aggregata)}
        />
      </div>
      <div style={{ overflowX: "auto" }}>
        <table className="small">
          <thead>
            <tr>
              <th>Trimestre</th>
              <th className="num">Società</th>
              <th className="num">Utile in crescita</th>
              <th className="num">Ricavi in crescita</th>
              <th className="num">Crescita utili</th>
              <th className="num">Crescita ricavi</th>
            </tr>
          </thead>
          <tbody>
            {[...data.trimestri].reverse().map((q) => (
              <tr key={q.trimestre}>
                <td>
                  {q.trimestre}
                  {q.in_corso ? " (in corso)" : ""}
                </td>
                <td className="num">{q.riportati}</td>
                <td className="num">{p(q.quota_utile_in_crescita)}</td>
                <td className="num">{p(q.quota_ricavi_in_crescita)}</td>
                <td className="num">{p(q.crescita_utili_aggregata)}</td>
                <td className="num">{p(q.crescita_ricavi_aggregata)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{data.nota}</p>
    </div>
  );
}
