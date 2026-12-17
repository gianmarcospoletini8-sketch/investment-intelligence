"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ErrorNote } from "@/components/bits";
import type { GeneralItem } from "@/lib/api";
import { api } from "@/lib/api";

const KIND_LABEL: Record<GeneralItem["tipo"], string> = {
  titolo: "Titolo",
  indice: "Indice",
  etf: "ETF",
};
const KINDS: { key: "tutti" | GeneralItem["tipo"]; label: string }[] = [
  { key: "tutti", label: "Tutti" },
  { key: "titolo", label: "Titoli" },
  { key: "indice", label: "Indici" },
  { key: "etf", label: "ETF" },
];
type Show = "tutti" | "fuori" | "dentro";
// stato del titolo nell'universo storico ("pronto" = prezzi e bilanci completi, non si mostra)
const STATO: Record<string, string> = {
  watchlist: "gia' in watchlist",
  da_fare: "dati storici non ancora scaricati",
  senza_prezzi: "prezzi storici incompleti",
  senza_cik: "emittente SEC non trovato: solo prezzi",
  senza_bilanci: "bilanci storici mancanti",
};

/** Elenco generale (ADR 0034): watchlist + titoli ed ETF dell'universo storico. La stella
 * aggiunge alla watchlist; gli aggiunti si possono togliere. */
export function GeneralList({
  items,
  error,
  onChange,
}: {
  items: GeneralItem[] | null;
  error: string | null;
  onChange: () => void;
}) {
  const [text, setText] = useState("");
  const [kind, setKind] = useState<"tutti" | GeneralItem["tipo"]>("tutti");
  const [show, setShow] = useState<Show>("fuori");
  const [group, setGroup] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [label, setLabel] = useState("");
  const [editing, setEditing] = useState<{ id: string; text: string } | null>(
    null,
  );
  const [msg, setMsg] = useState<{
    id: string;
    text: string;
    ok: boolean;
  } | null>(null);

  const all = useMemo(() => items ?? [], [items]);
  const groups = useMemo(
    () =>
      Array.from(
        new Set(
          all
            .filter((i) => kind === "tutti" || i.tipo === kind)
            .map((i) => i.gruppo ?? ""),
        ),
      )
        .filter(Boolean)
        .sort(),
    [all, kind],
  );
  const labels = useMemo(
    () =>
      Array.from(new Set(all.flatMap((i) => i.etichette ?? []))).sort((a, b) =>
        a.localeCompare(b, "it", { sensitivity: "base" }),
      ),
    [all],
  );
  const q = text.trim().toLowerCase();
  const rows = all.filter(
    (i) =>
      (kind === "tutti" || i.tipo === kind) &&
      (show === "tutti" ||
        (show === "fuori" ? !i.in_watchlist : i.in_watchlist)) &&
      (!group || i.gruppo === group) &&
      (!label || (i.etichette ?? []).includes(label)) &&
      (!q ||
        i.id.toLowerCase().includes(q) ||
        (i.nome ?? "").toLowerCase().includes(q)),
  );
  const count = (k: string) =>
    all.filter((i) => k === "tutti" || i.tipo === k).length;

  const act = async (i: GeneralItem, add: boolean) => {
    setBusy(i.id);
    setMsg(null);
    try {
      if (add) await api.addToWatchlist(i.id);
      else await api.removeFromWatchlist(i.id);
      setMsg({
        id: i.id,
        ok: true,
        text: add
          ? `${i.id} aggiunto alla watchlist. Da stasera alle 23:00 se ne aggiornano ${i.tipo === "titolo" ? "prezzi e bilanci" : "i prezzi"}.`
          : `${i.id} tolto dalla watchlist (i dati gia' scaricati restano).`,
      });
      onChange();
    } catch (e) {
      setMsg({ id: i.id, ok: false, text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const saveLabels = async () => {
    if (!editing) return;
    setBusy(editing.id);
    setMsg(null);
    try {
      await api.setLabels(
        editing.id,
        editing.text.split(",").map((x) => x.trim()),
      );
      setEditing(null);
      onChange();
    } catch (e) {
      setMsg({ id: editing.id, ok: false, text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <ErrorNote error={error} />
      <div className="actions">
        <span className="seg">
          {KINDS.map((k) => (
            <button
              key={k.key}
              className={kind === k.key ? undefined : "secondary"}
              onClick={() => {
                setKind(k.key);
                setGroup("");
              }}
            >
              {k.label} ({count(k.key)})
            </button>
          ))}
        </span>
        <input
          className="search"
          type="search"
          placeholder="Cerca simbolo o nome..."
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <select
          className="plain-select"
          value={show}
          onChange={(e) => setShow(e.target.value as Show)}
        >
          <option value="fuori">Solo non in watchlist</option>
          <option value="dentro">Solo in watchlist</option>
          <option value="tutti">Tutti</option>
        </select>
        <select
          className="plain-select"
          value={label}
          title="Le tue liste: etichette come dividendi, da studiare, Europa"
          onChange={(e) => {
            setLabel(e.target.value);
            if (e.target.value) setShow("tutti");
          }}
        >
          <option value="">Ogni etichetta</option>
          {labels.map((l) => (
            <option key={l} value={l}>
              {l} ({all.filter((i) => (i.etichette ?? []).includes(l)).length})
            </option>
          ))}
        </select>
        <select
          className="plain-select"
          value={group}
          onChange={(e) => setGroup(e.target.value)}
        >
          <option value="">Ogni gruppo</option>
          {groups.map((g) => (
            <option key={g} value={g}>
              {g}
            </option>
          ))}
        </select>
      </div>
      {msg ? (
        <p className={msg.ok ? "notice" : "notice error"}>
          {msg.text}{" "}
          {msg.ok && all.find((i) => i.id === msg.id)?.dati_al ? (
            <Link href={`/titolo/${encodeURIComponent(msg.id)}`}>
              Apri la pagina di {msg.id}
            </Link>
          ) : null}
        </p>
      ) : null}
      <p className="small muted">
        {rows.length} su {all.length}. Clic sul simbolo = apri la sua pagina
        (anche fuori dalla watchlist, se ci sono prezzi). La stella vuota ☆
        aggiunge alla watchlist; ★ = gia&apos; seguito ogni notte. Con
        &quot;etichette&quot; crei le tue liste (es. dividendi, da studiare,
        Europa), separate da virgole.
      </p>
      <div className="scroll-box">
        <table>
          <thead>
            <tr>
              <th style={{ width: 70 }}>Watchlist</th>
              <th>Simbolo</th>
              <th>Nome</th>
              <th>Tipo</th>
              <th>Gruppo</th>
              <th>Etichette</th>
              <th>Prezzi fino al</th>
              <th>Note</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((i) => (
              <tr key={i.id}>
                <td>
                  {i.in_watchlist ? (
                    <span className="star on" title="Nella watchlist">
                      ★
                      {i.aggiunto ? (
                        <button
                          className="link small"
                          disabled={busy === i.id}
                          title="Togli dalla watchlist"
                          onClick={() => act(i, false)}
                        >
                          togli
                        </button>
                      ) : null}
                    </span>
                  ) : i.aggiungibile ? (
                    <button
                      className="star-btn"
                      disabled={busy !== null}
                      title={`Aggiungi ${i.id} alla watchlist`}
                      aria-label={`Aggiungi ${i.id} alla watchlist`}
                      onClick={() => act(i, true)}
                    >
                      {busy === i.id ? "…" : "☆"}
                    </button>
                  ) : (
                    <span className="muted small" title={i.motivo ?? undefined}>
                      –
                    </span>
                  )}
                </td>
                <td>
                  {i.in_watchlist || i.dati_al ? (
                    <Link
                      href={`/titolo/${encodeURIComponent(i.id)}`}
                      title={`Apri la pagina di ${i.id}`}
                    >
                      <strong>{i.id}</strong>
                    </Link>
                  ) : (
                    <strong
                      className="muted"
                      title="Nessun prezzo salvato: pagina non disponibile"
                    >
                      {i.id}
                    </strong>
                  )}
                </td>
                <td className="small">
                  {i.nome ?? <span className="muted">-</span>}
                </td>
                <td className="small">{KIND_LABEL[i.tipo]}</td>
                <td className="small">
                  {i.gruppo ?? <span className="muted">-</span>}
                </td>
                <td className="small">
                  {editing?.id === i.id ? (
                    <span className="nowrap">
                      <input
                        className="search"
                        autoFocus
                        value={editing.text}
                        placeholder="dividendi, Europa"
                        aria-label={`Etichette di ${i.id}`}
                        onChange={(e) =>
                          setEditing({ id: i.id, text: e.target.value })
                        }
                        onKeyDown={(e) => {
                          if (e.key === "Enter") void saveLabels();
                          if (e.key === "Escape") setEditing(null);
                        }}
                      />{" "}
                      <button
                        className="link small"
                        disabled={busy === i.id}
                        onClick={() => void saveLabels()}
                      >
                        salva
                      </button>{" "}
                      <button
                        className="link small"
                        onClick={() => setEditing(null)}
                      >
                        annulla
                      </button>
                    </span>
                  ) : (
                    <>
                      {(i.etichette ?? []).map((l) => (
                        <button
                          key={l}
                          className="badge"
                          title={`Mostra solo l'etichetta ${l}`}
                          onClick={() => {
                            setLabel(l);
                            setShow("tutti");
                          }}
                        >
                          {l}
                        </button>
                      ))}{" "}
                      <button
                        className="link small"
                        title={`Modifica le etichette di ${i.id}`}
                        onClick={() =>
                          setEditing({
                            id: i.id,
                            text: (i.etichette ?? []).join(", "),
                          })
                        }
                      >
                        {(i.etichette ?? []).length
                          ? "modifica"
                          : "+ etichetta"}
                      </button>
                    </>
                  )}
                </td>
                <td className="small nowrap">
                  {i.dati_al ?? <span className="muted">nessuno</span>}
                </td>
                <td className="small muted">
                  {[
                    i.stato && i.stato !== "pronto"
                      ? (STATO[i.stato] ?? i.stato)
                      : null,
                    i.motivo,
                    i.nota,
                  ]
                    .filter(Boolean)
                    .join("; ")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {items === null && !error ? (
        <p className="muted small">Caricamento...</p>
      ) : null}
    </>
  );
}
