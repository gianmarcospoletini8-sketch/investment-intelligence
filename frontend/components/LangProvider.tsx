"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { LANG_KEY, type Lang, parseLang, pick } from "@/lib/i18n";

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({
  lang: "it",
  setLang: () => {},
});

/** Lingua dell'interfaccia salvata nel browser (ADR 0120). Italiano finche' non si sceglie. */
export function LangProvider({ children }: { children: React.ReactNode }) {
  const [lang, setState] = useState<Lang>("it");
  useEffect(() => {
    setState(parseLang(window.localStorage.getItem(LANG_KEY)));
  }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const setLang = useCallback((l: Lang) => {
    window.localStorage.setItem(LANG_KEY, l);
    setState(l);
  }, []);
  return <Ctx.Provider value={{ lang, setLang }}>{children}</Ctx.Provider>;
}

export function useLang() {
  return useContext(Ctx);
}

/** tr("testo italiano", "English text"): il testo nella lingua scelta. */
export function useTr() {
  const { lang } = useLang();
  return useCallback((it: string, en: string) => pick(lang, it, en), [lang]);
}
