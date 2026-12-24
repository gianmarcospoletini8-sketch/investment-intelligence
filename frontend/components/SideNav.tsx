"use client";

// Menu laterale (ADR 0150): le pagine in gruppi che si aprono e chiudono. Il gruppo della
// pagina aperta e' sempre visibile; gli altri restano come li ha lasciati l'utente.

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useTr } from "@/components/LangProvider";
import { activeHref, NAV_GROUPS } from "@/lib/i18n";

const KEY = "iip_menu_gruppi";
const DEFAULT_OPEN = ["giorno", "decidere"];

/** Tracciati 20x20 delle icone dei gruppi. */
const ICONS: Record<string, string> = {
  giorno: "M10 5a5 5 0 1 0 0 10a5 5 0 0 0 0-10M10 1v1.5M10 17.5V19M1 10h1.5M17.5 10H19",
  decidere: "M3 10.5l4.5 4.5L17 5",
  portafoglio: "M2.5 6.5h15v10h-15zM7 6.5V4h6v2.5M2.5 11h15",
  strategie: "M2.5 15.5l5-5.5 3.5 3 6.5-8M13 5h4.5v4.5",
  mercati: "M4 17V9M8 17V4M12 17v-6M16 17V7",
  sistema: "M3 6h8M15 6h2M3 14h2M9 14h8M13 4v4M7 12v4",
};

function Icon({ name }: { name: string }) {
  return (
    <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
      <path d={ICONS[name]} fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function readOpen(): string[] {
  try {
    const saved: unknown = JSON.parse(window.localStorage.getItem(KEY) ?? "null");
    return Array.isArray(saved) ? saved.filter((x): x is string => typeof x === "string") : DEFAULT_OPEN;
  } catch {
    return DEFAULT_OPEN;
  }
}

export function SideNav() {
  const tr = useTr();
  const current = activeHref(usePathname());
  const currentGroup = NAV_GROUPS.find((g) => g.items.some(([h]) => h === current))?.key;
  const [open, setOpen] = useState<string[]>(DEFAULT_OPEN);
  const [drawer, setDrawer] = useState(false); // solo telefono: il menu a scomparsa

  useEffect(() => setOpen(readOpen()), []);
  useEffect(() => {
    if (!drawer) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawer(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawer]);

  const toggle = (key: string) => {
    const next = open.includes(key) ? open.filter((k) => k !== key) : [...open, key];
    setOpen(next);
    window.localStorage.setItem(KEY, JSON.stringify(next));
  };

  return (
    <div className={drawer ? "side drawer-open" : "side"}>
      <div className="side-head">
        <Link href="/" className="brand" onClick={() => setDrawer(false)}>
          <svg viewBox="0 0 28 28" width="28" height="28" aria-hidden="true">
            <rect width="28" height="28" rx="7" fill="#f4f7f6" />
            <path d="M7 20v-5M12 20V9M17 20v-7M22 20V6" stroke="#0f3038" strokeWidth="2.6" strokeLinecap="round" transform="translate(-.5 1)" />
          </svg>
          <span>Investment Intelligence</span>
        </Link>
        <button className="menu-button" aria-expanded={drawer} aria-controls="menu" onClick={() => setDrawer(!drawer)}>
          {drawer ? tr("Chiudi", "Close") : "Menu"}
        </button>
      </div>
      <nav id="menu" aria-label={tr("Menu principale", "Main menu")}>
        {NAV_GROUPS.map((g) => {
          const here = g.key === currentGroup;
          const shown = here || open.includes(g.key);
          return (
            <div key={g.key} className="nav-group">
              <button className="nav-title" aria-expanded={shown} aria-disabled={here} onClick={() => !here && toggle(g.key)}>
                <Icon name={g.key} />
                <span>{tr(g.it, g.en)}</span>
                {here ? null : (
                  <svg className="chevron" viewBox="0 0 12 12" width="12" height="12" aria-hidden="true">
                    <path d="M3 4.5l3 3 3-3" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                  </svg>
                )}
              </button>
              {shown ? (
                <ul>
                  {g.items.map(([href, it, en]) => (
                    <li key={href}>
                      <Link href={href} aria-current={href === current ? "page" : undefined} onClick={() => setDrawer(false)}>
                        {tr(it, en)}
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          );
        })}
      </nav>
    </div>
  );
}
