// Dados gerados diariamente pelo pipeline Python (web/data/*.json), lidos no momento do build.
import metaJson from "@/data/meta.json";
import matchesJson from "@/data/matches.json";
import alertsJson from "@/data/alerts.json";
import historyJson from "@/data/history.json";
import backtestJson from "@/data/backtest.json";

export type Price = { book: string; odd: number } | null;

/** Uma seleção de golos (total ou ambas marcam). */
export type Entry = {
  key: string;
  market: string;
  group: string;
  label: string;
  line: number | null;
  side: string;
  p: number;                 // probabilidade ajustada ao preço da Pinnacle (ou só do Poisson, se não houver preço)
  p_model: number | null;    // só Poisson
  fair: number | null;
  min_odd: number | null;    // null quando não há preço da Pinnacle
  exact: boolean;            // a Pinnacle tem preço direto para esta linha
  best: Price;
  edge: number | null;
  value: boolean;
  kelly_min: number;
  verdict?: Verdict | null;
  verdict_reason?: string | null;
};

export type Verdict = "confirma" | "neutro" | "veto";

export type NewsLink = { title: string; source: string; date: string | null; link: string };
export type Analysis = {
  resumo: string;
  casa: { momento: string; estilo: string; abordagem: string } | null;
  fora: { momento: string; estilo: string; abordagem: string } | null;
  chaves: string[];
  noticias: { equipa: string; texto: string }[];
  apostas: Record<string, { veredito: Verdict; razao: string }>;
  confianca: number;
  source: string;
  created: string;
  links?: NewsLink[];
};

export type TeamContext = {
  team: string; league: string | null;
  table: { pos: number; j: number; v: number; e: number; d: number; gm: number; gs: number; pts: number; of: number } | null;
  form: { date: string; venue: string; opp: string; score: string; res: string }[];
  form_str: string;
  last10: Record<string, number | null>;
  venue: { label: string; j: number; v: number; e: number; d: number; gm: number | null; gs: number | null };
  rest_days: number;
};
export type MatchContext = { home: TeamContext | null; away: TeamContext | null; h2h: { date: string; home: string; away: string; score: string }[] };

export type Match = {
  id: string;
  comp: string;
  kickoff: string;
  home: string;
  away: string;
  odds_at: string | null;
  goals: {
    source: "pinnacle" | "modelo" | null;
    total?: number;
    line?: number | null;
    dist?: number[];         // P(0), P(1), ..., P(5), P(6 ou mais)
    xg?: [number, number];
    xg_model?: [number, number];
  };
  entries: Entry[];
  analysis?: Analysis | null;
  context?: MatchContext | null;
};

export type Alert = Entry & { id: string; comp: string; kickoff: string; home: string; away: string; odds_at: string | null };
/** Usado só por components/PickTable.tsx, da versão anterior do site. */
export type Pick = Alert & { ref?: Price; value_ref?: boolean };

export type Competition = { key: string; name: string; flag: string; tier: number };
export type Meta = {
  generated_at: string; credits_remaining: number | null; clubelo: boolean; competitions: Competition[];
  edges: { line: number; near: number; far: number }; kelly_fraction: number; kelly_cap: number; user_books: string[];
  odds_range: [number, number]; analyst?: string | null;
};

export type Agg = { n: number; wins?: number; hit?: number; profit_min?: number; roi_min?: number; profit_best?: number; roi_best?: number; avg_odd?: number };
export type HistoryItem = {
  pick_id: string; event_id: string; comp: string; kickoff: string; home: string; away: string;
  market: string; side: string; line: number | null; label: string; p: number; fair: number; min_odd: number;
  best: Price; edge: number; flagged_at: string; status: string; score: string | null;
  result: number | null; profit_min: number | null; profit_best: number | null;
  verdict?: Verdict | null; verdict_reason?: string | null;
};
export type History = {
  summary: {
    total: Agg; by_comp: Record<string, Agg>; by_side: Record<string, Agg>; curve: { t: string; u: number }[]; pending: number;
    by_verdict: Record<string, Agg>; vetoed: Agg; previous: Agg;
  };
  items: HistoryItem[];
};

export type StratAgg = { n: number; roi?: number; se?: number; clv?: number; avg_odd?: number; by_season?: Record<string, { n: number; roi: number }> };
export type Calibration = { n: number; real: number; pred: number; ll_model: number; ll_adjusted: number; bins: { p: number; real: number; n: number }[] };
export type Backtest = {
  generated_at: string; seasons: [number, number]; matches: number;
  calibration: Record<string, Calibration>;
  poisson_bets: Record<string, StratAgg>;
  value: Record<string, StratAgg>;
  curve: { t: string; u: number }[];
};

export const meta = metaJson as unknown as Meta;
export const matches = matchesJson as unknown as Match[];
export const alerts = alertsJson as unknown as Alert[];
export const history = historyJson as unknown as History;
export const backtest = backtestJson as unknown as Backtest;

export * from "./format";
