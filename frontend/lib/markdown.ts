// Markdown minimo delle schede di config/strategie (ADR 0100): titoli ##/###, paragrafi,
// elenchi puntati e numerati, grassetto. Niente HTML: il testo resta testo.

export type Block =
  | { kind: "h2"; text: string }
  | { kind: "h3"; text: string }
  | { kind: "p"; text: string }
  | { kind: "ul"; items: string[] }
  | { kind: "ol"; items: string[] };

export type Span = { bold: boolean; text: string };

export function parseBlocks(src: string): Block[] {
  const out: Block[] = [];
  let para: string[] = [];
  let list: { kind: "ul" | "ol"; items: string[] } | null = null;
  const flush = () => {
    if (para.length) out.push({ kind: "p", text: para.join(" ") });
    para = [];
    if (list) out.push(list);
    list = null;
  };
  for (const raw of src.replace(/\r\n/g, "\n").split("\n")) {
    const line = raw.trim();
    if (!line) {
      flush();
      continue;
    }
    const h = /^(#{2,3})\s+(.*)$/.exec(line);
    if (h) {
      flush();
      out.push({ kind: h[1].length === 2 ? "h2" : "h3", text: h[2] });
      continue;
    }
    const ul = /^[-*]\s+(.*)$/.exec(line);
    const ol = /^\d+[.)]\s+(.*)$/.exec(line);
    const item = ul ?? ol;
    if (item) {
      const kind = ul ? "ul" : "ol";
      if (para.length) {
        out.push({ kind: "p", text: para.join(" ") });
        para = [];
      }
      if (!list || list.kind !== kind) {
        if (list) out.push(list);
        list = { kind, items: [] };
      }
      list.items.push(item[1]);
      continue;
    }
    if (list) {
      // riga che continua l'ultima voce dell'elenco
      list.items[list.items.length - 1] += ` ${line}`;
      continue;
    }
    para.push(line);
  }
  flush();
  return out;
}

export function spans(text: string): Span[] {
  const out: Span[] = [];
  const parts = text.split(/\*\*(.+?)\*\*/);
  parts.forEach((t, i) => {
    if (t) out.push({ bold: i % 2 === 1, text: t });
  });
  return out;
}
