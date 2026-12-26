import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { AR } from "./ar";
import { AR_LABELS } from "./ar-labels";
import { setApiLanguage } from "./api";

export type Lang = "en" | "ar";
type Vars = Record<string, string | number>;

type I18n = {
  lang: Lang;
  setLang: (lang: Lang) => void;
  /** Translates English source copy; text without an Arabic entry stays English. */
  t: (text: string, vars?: Vars) => string;
  /** Human label for an API code such as `needs_some_support` or an area name. */
  label: (code: string | null | undefined) => string;
  date: (iso: string | null | undefined) => string;
  dateTime: (iso: string | null | undefined) => string;
  money: (value: string | number | null | undefined) => string;
};

const LANG_KEY = "kinly.lang";

function humanize(code: string): string {
  const text = code.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function fill(text: string, vars?: Vars): string {
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (match, key: string) => String(vars[key] ?? match));
}

function build(lang: Lang, setLang: (lang: Lang) => void): I18n {
  const locale = lang === "ar" ? "ar-EG" : "en-GB";
  const format = (iso: string | null | undefined, options: Intl.DateTimeFormatOptions) => {
    if (!iso) return "—";
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? iso : new Intl.DateTimeFormat(locale, options).format(d);
  };
  return {
    lang,
    setLang,
    t: (text, vars) => fill(lang === "ar" ? (AR[text] ?? text) : text, vars),
    label: (code) => {
      if (!code) return "—";
      if (lang === "ar") return AR_LABELS[code] ?? humanize(code);
      return /^[a-z_]+$/.test(code) ? humanize(code) : code;
    },
    date: (iso) => format(iso, { dateStyle: "medium" }),
    dateTime: (iso) => format(iso, { dateStyle: "medium", timeStyle: "short" }),
    money: (value) => {
      if (value === null || value === undefined || value === "") return "—";
      const n = Number(value);
      if (Number.isNaN(n)) return String(value);
      const amount = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(n);
      return lang === "ar" ? `${amount} ج.م` : `EGP ${amount}`;
    },
  };
}

const I18nContext = createContext<I18n>(build("en", () => {}));

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");

  useEffect(() => {
    if (window.localStorage.getItem(LANG_KEY) === "ar") setLangState("ar");
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    setApiLanguage(lang);
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    window.localStorage.setItem(LANG_KEY, next);
    setLangState(next);
  }, []);

  const value = useMemo(() => build(lang, setLang), [lang, setLang]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18n {
  return useContext(I18nContext);
}
