"use client";

// Calcolatore BTP e titoli di Stato (ADR 0126): rendimento lordo e netto, duration, rischio
// tasso, spread stimato sulla curva BCE AAA e confronto con un conto deposito.

import { useState } from "react";
import { ErrorNote } from "@/components/bits";
import { useTr } from "@/components/LangProvider";
import { api, type BondCalc } from "@/lib/api";
import { num, pct } from "@/lib/format";

export default function BondPage() {
  const tr = useTr();
  const [price, setPrice] = useState(98);
  const [coupon, setCoupon] = useState(3);
  const [maturity, setMaturity] = useState("2031-12-01");
  const [freq, setFreq] = useState(2);
  const [tax, setTax] = useState(12.5);
  const [deposit, setDeposit] = useState<number | "">(3);
  const [out, setOut] = useState<BondCalc | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setOut(
        await api.bondCalc({
          prezzo: price,
          cedola: coupon / 100,
          scadenza: maturity,
          frequenza: freq,
          aliquota: tax / 100,
          deposito: deposit === "" ? undefined : deposit / 100,
        }),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const rows: [string, string][] = out
    ? [
        [
          tr("Anni alla scadenza", "Years to maturity"),
          num(out.anni_alla_scadenza, 2),
        ],
        [
          tr("Cedole rimanenti", "Coupons left"),
          `${out.cedole_rimanenti} (${tr("prossima", "next")} ${out.cedola_successiva})`,
        ],
        [tr("Rateo maturato", "Accrued interest"), num(out.rateo, 3)],
        [
          tr("Prezzo tel quel (pagato davvero)", "Dirty price (actually paid)"),
          num(out.prezzo_tel_quel, 3),
        ],
        [
          tr("Rendimento lordo a scadenza", "Gross yield to maturity"),
          pct(out.rendimento_lordo, 2),
        ],
        [
          tr("Rendimento netto", "Net yield"),
          `${pct(out.rendimento_netto, 2)} (${tr("imposta", "tax")} ${pct(out.aliquota, 1)})`,
        ],
        [
          tr("Netto dopo il bollo 0,2%", "Net after 0.2% stamp duty"),
          pct(out.rendimento_netto_dopo_bollo, 2),
        ],
        [
          tr("Duration modificata", "Modified duration"),
          num(out.duration_modificata, 2),
        ],
        [tr("Convessità", "Convexity"), num(out.convessita, 1)],
        ...Object.entries(out.tassi).map(([bp, s]): [string, string] => [
          tr(
            `Se i tassi salgono/scendono di ${bp} pb`,
            `If rates move ${bp} bp`,
          ),
          `${num(s.prezzo, 2)} (${pct(s.variazione, 1)})`,
        ]),
      ]
    : [];

  return (
    <>
      <h1>{tr("Calcolatore BTP", "Bond calculator")}</h1>
      <p className="muted">
        {tr(
          "Inserisci prezzo, cedola e scadenza di un BTP o di un altro titolo di Stato: vedi quanto rende davvero al netto di imposte e bollo, quanto rischi se i tassi cambiano e come si confronta con la curva BCE AAA e con un conto deposito.",
          "Enter price, coupon and maturity of a government bond: see its real yield net of tax and stamp duty, the risk if rates move, and how it compares with the ECB AAA curve and a deposit account.",
        )}
      </p>
      <div className="card">
        <div className="actions">
          <label>
            {tr("Prezzo (secco, su 100)", "Clean price (per 100)")}{" "}
            <input
              type="number"
              step={0.01}
              value={price}
              onChange={(e) => setPrice(Number(e.target.value))}
              style={{ width: 90 }}
            />
          </label>
          <label>
            {tr("Cedola annua %", "Annual coupon %")}{" "}
            <input
              type="number"
              step={0.05}
              min={0}
              value={coupon}
              onChange={(e) => setCoupon(Number(e.target.value))}
              style={{ width: 80 }}
            />
          </label>
          <label>
            {tr("Scadenza", "Maturity")}{" "}
            <input
              type="date"
              value={maturity}
              onChange={(e) => setMaturity(e.target.value)}
            />
          </label>
          <label>
            {tr("Cedole all'anno", "Coupons per year")}{" "}
            <select
              value={freq}
              onChange={(e) => setFreq(Number(e.target.value))}
            >
              {[1, 2, 4, 12].map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </select>
          </label>
          <label>
            {tr("Imposta %", "Tax %")}{" "}
            <input
              type="number"
              step={0.5}
              min={0}
              value={tax}
              onChange={(e) => setTax(Number(e.target.value))}
              style={{ width: 70 }}
            />
          </label>
          <label>
            {tr("Conto deposito lordo %", "Deposit account gross %")}{" "}
            <input
              type="number"
              step={0.1}
              min={0}
              value={deposit}
              onChange={(e) =>
                setDeposit(e.target.value === "" ? "" : Number(e.target.value))
              }
              style={{ width: 70 }}
            />
          </label>
          <button onClick={() => void run()} disabled={busy || !maturity}>
            {busy
              ? tr("Calcolo...", "Calculating...")
              : tr("Calcola", "Calculate")}
          </button>
        </div>
        <ErrorNote error={error} />
      </div>
      {out ? (
        <div className="card">
          <table>
            <tbody>
              {rows.map(([k, v]) => (
                <tr key={k}>
                  <td className="small">{k}</td>
                  <td>{v}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {out.minusvalenza_a_scadenza > 0 ? (
            <p className="small muted">
              {tr(
                `Comprato sopra 100: a scadenza perdi ${num(out.minusvalenza_a_scadenza, 2)} per 100 di nominale. Per i titoli di Stato questa minusvalenza va nello zainetto fiscale.`,
                `Bought above par: at maturity you lose ${num(out.minusvalenza_a_scadenza, 2)} per 100 nominal, usable as a tax loss.`,
              )}
            </p>
          ) : null}
          {out.conto_deposito ? (
            <p>
              {tr("Conto deposito netto", "Deposit net")}{" "}
              {pct(out.conto_deposito.netto_dopo_bollo, 2)} ·{" "}
              {tr("titolo meno deposito", "bond minus deposit")}{" "}
              <strong>
                {pct(out.conto_deposito.differenza_titolo_meno_deposito, 2)}
              </strong>
            </p>
          ) : null}
          {out.curva_aaa ? (
            <p>
              {tr("Curva BCE AAA del", "ECB AAA curve of")} {out.curva_aaa.del}:{" "}
              {pct(out.curva_aaa.tasso_stessa_scadenza, 2)}{" "}
              {tr("alla stessa scadenza", "at the same maturity")} ·{" "}
              {tr("spread stimato", "estimated spread")}{" "}
              <strong>{num(out.curva_aaa.spread_stimato * 10000, 0)} pb</strong>
            </p>
          ) : (
            <p className="small muted">
              {tr(
                "Curva BCE AAA non disponibile o vecchia di oltre 10 giorni.",
                "ECB AAA curve unavailable or older than 10 days.",
              )}
            </p>
          )}
          <p className="small muted">{out.avvertenza}</p>
        </div>
      ) : null}
    </>
  );
}
