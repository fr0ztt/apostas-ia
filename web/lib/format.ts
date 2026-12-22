// Formatação e metadados pequenos: seguro para importar em componentes do browser
// (NÃO importar lib/data.ts em componentes "use client": levaria todos os JSON para o browser).
import metaJson from "@/data/meta.json";

type Competition = { key: string; name: string; flag: string; tier: number };
const competitions = (metaJson as unknown as { competitions: Competition[] }).competitions;

export const compByKey: Record<string, Competition> = Object.fromEntries(competitions.map((c) => [c.key, c]));

export const MARKET_NAMES: Record<string, string> = {
  ou: "Total de golos", btts: "Ambas marcam", "1x2": "Resultado (1X2)", dc: "Dupla hipótese", ah: "Handicap asiático",
};

// ------------------------------------------------------------------ formatação (hora de Lisboa)
const TZ = "Europe/Lisbon";
export function fmtDateTime(iso: string): string {
  return new Intl.DateTimeFormat("pt-PT", { timeZone: TZ, weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}
export function fmtDay(iso: string): string {
  return new Intl.DateTimeFormat("pt-PT", { timeZone: TZ, weekday: "long", day: "numeric", month: "long" }).format(new Date(iso));
}
export function dayKey(iso: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(iso));
}
export function fmtTime(iso: string): string {
  return new Intl.DateTimeFormat("pt-PT", { timeZone: TZ, hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}
/** Números com vírgula decimal, como em Portugal. */
export const num = (x: number | null | undefined, d = 2) => (x == null ? "—" : x.toFixed(d).replace(".", ","));
export const pct = (x: number | null | undefined, d = 1) => (x == null ? "—" : `${num(x * 100, d)}%`);
export const signedPct = (x: number | null | undefined, d = 1) => (x == null ? "—" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${num(Math.abs(x) * 100, d)}%`);
export const odd = (x: number | null | undefined) => num(x, 2);
export const VERDICT_LABEL: Record<string, string> = { confirma: "Confirmada", neutro: "Neutra", veto: "Vetada" };
export const VERDICT_BADGE: Record<string, string> = { confirma: "green", neutro: "blue", veto: "red" };
export function analystLabel(source: string | null | undefined): string {
  if (!source || source === "automatico") return "leitura automática feita das estatísticas (sem IA)";
  const [prov, model] = source.split(":");
  return `${prov === "gemini" ? "Gemini" : prov === "groq" ? "Groq" : prov} (${model})`;
}
export const compLabel = (k: string) => (compByKey[k] ? `${compByKey[k].flag} ${compByKey[k].name}` : k);
