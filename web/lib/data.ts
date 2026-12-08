// Dados gerados diariamente pelo pipeline Python (web/data/*.json), lidos no momento do build.
import metaJson from "@/data/meta.json";
import matchesJson from "@/data/matches.json";
import picksJson from "@/data/picks.json";
import historyJson from "@/data/history.json";
import backtestJson from "@/data/backtest.json";

export type Price = { book: string; odd: number } | null;

export type Entry = {
  key: string;
  market: string;
  group: string;
  label: string;
  line: number | null;
  side: string | null;
  source: "pinnacle" | "modelo";
  p?: number;
  p_model?: number | null;
  fair: number | null;
  min_odd?: number;
  ref?: Price;
  best?: Price;
  edge?: number | null;
  value?: boolean;
  value_ref?: boolean;
  kelly_min?: number;
  kelly_best?: number;
  verdict?: Verdict;
  verdict_reason?: string;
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
export type MatchContext = { home: TeamContext | null; away: TeamContext | null; h2h: { date: string; home: string; away: string; score: string }[]; elo: [number, number] | null };

export type Match = {
  id: string;
  comp: string;
  kickoff: string;
  home: string;
  away: string;
  odds_at: string | null;
  has_pinnacle: boolean;
  model: {
    xg?: [number, number];
    corners?: [number, number];
    source?: string;
    elo?: [number, number];
    elo_source?: string;
    strength?: { home: { att: number; def: number }; away: { att: number; def: number } };
  };
  entries: Entry[];
  analysis?: Analysis;
  context?: MatchContext | null;
};

export type Pick = Entry & { id: string; comp: string; kickoff: string; home: string; away: string; odds_at: string | null };

export type Combo = {
  legs: { id: string; comp: string; kickoff: string; home: string; away: string; label: string; fair: number; min_odd: number; best: Price; p: number }[];
  p: number; fair: number; min_odd: number; best_odd: number; ev: number; kelly: number;
};

export type Competition = { key: string; name: string; flag: string; tier: number };
export type Meta = {
  generated_at: string; credits_remaining: number | null; clubelo: boolean; competitions: Competition[];
  min_edge: Record<string, number>; kelly_fraction: number; kelly_cap: number; user_books: string[];
  odds_range?: [number, number]; analyst?: string | null;
};

export type Agg = { n: number; wins?: number; hit?: number; profit_min?: number; roi_min?: number; profit_best?: number; roi_best?: number; avg_odd?: number };
export type HistoryItem = {
  pick_id: string; event_id: string; comp: string; kickoff: string; home: string; away: string;
  market: string; side: string; line: number | null; label: string; p: number; fair: number; min_odd: number;
  best: Price; ref: Price; edge: number; flagged_at: string; status: string; score: string | null;
  result: number | null; profit_min: number | null; profit_best: number | null;
  verdict?: Verdict | null; verdict_reason?: string | null; highlight?: boolean;
};
export type History = {
  summary: {
    total: Agg; by_comp: Record<string, Agg>; by_market: Record<string, Agg>; curve: { t: string; u: number }[]; pending: number;
    by_verdict?: Record<string, Agg>; highlights?: Agg; vetoed?: Agg;
  };
  items: HistoryItem[];
};

export type StratAgg = { n: number; roi?: number; se?: number; clv?: number; avg_odd?: number; by_season?: Record<string, number> };
export type Backtest = {
  generated_at: string;
  value: { strategies: Record<string, StratAgg & { market: string; book: string; edge: number }>; combined: StratAgg; curve: { t: string; u: number }[] };
  accuracy: Record<string, { n: number; model: number; market: number }>;
};

export const meta = metaJson as unknown as Meta;
export const matches = matchesJson as unknown as Match[];
export const picks = picksJson as unknown as { value: Pick[]; safe: Pick[]; combos: Combo[]; highlights?: Pick[] };
export const history = historyJson as unknown as History;
export const backtest = backtestJson as unknown as Backtest;

export * from "./format";
