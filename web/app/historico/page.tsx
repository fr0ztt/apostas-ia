import EquityCurve from "@/components/EquityCurve";
import { VERDICT_BADGE, VERDICT_LABEL, compLabel, fmtDateTime, history, num, odd, pct, signedPct } from "@/lib/data";
import type { Agg, HistoryItem } from "@/lib/data";

export const metadata = { title: "Histórico — Apostas IA" };

const STATUS: Record<string, string> = {
  pendente: "À espera", ganha: "Ganha", perdida: "Perdida", "meia ganha": "Meia ganha",
  "meia perdida": "Meia perdida", devolvida: "Devolvida", "sem resultado": "Sem resultado",
};

const SIDE: Record<string, string> = { over: "Mais golos", under: "Menos golos", sim: "Ambas marcam", nao: "Não marcam ambas" };

function AggTable({ title, rows, label }: { title: string; rows: Record<string, Agg>; label: (k: string) => string }) {
  const keys = Object.keys(rows).sort((a, b) => rows[b].n - rows[a].n);
  if (!keys.length) return null;
  return (
    <div className="card">
      <h3 style={{ marginTop: 0 }}>{title}</h3>
      <table>
        <thead><tr><th></th><th className="num">Apostas</th><th className="num">Acerto</th><th className="num">À mínima</th><th className="num">À melhor</th></tr></thead>
        <tbody>
          {keys.map((k) => (
            <tr key={k}>
              <td>{label(k)}</td>
              <td className="num">{rows[k].n}</td>
              <td className="num">{pct(rows[k].hit, 0)}</td>
              <td className={`num ${(rows[k].roi_min ?? 0) >= 0 ? "pos" : "neg"}`}>{signedPct(rows[k].roi_min)}</td>
              <td className={`num ${(rows[k].roi_best ?? 0) >= 0 ? "pos" : "neg"}`}>{signedPct(rows[k].roi_best)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const units = (x: number | null | undefined) => (x == null ? "—" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${num(Math.abs(x))} u`);

function Bets({ items }: { items: HistoryItem[] }) {
  if (!items.length) return <div className="card muted">Ainda não há apostas registadas.</div>;
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Jogo</th><th>Aposta</th><th className="num">Odd mínima</th><th className="num">Melhor</th><th>Resultado</th><th className="num">Lucro</th></tr></thead>
        <tbody>
          {items.map((h) => (
            <tr key={h.pick_id}>
              <td className="teams"><div className="small muted">{fmtDateTime(h.kickoff)} · {compLabel(h.comp)}</div>{h.home} – {h.away}</td>
              <td>
                {h.label.replace(/(\d)\.(\d)/g, "$1,$2")}{" "}
                {h.verdict && <span className={`badge ${VERDICT_BADGE[h.verdict]}`} title={h.verdict_reason ?? ""}>{VERDICT_LABEL[h.verdict]}</span>}
              </td>
              <td className="num">{odd(h.min_odd)}</td>
              <td className="num">{h.best ? `${odd(h.best.odd)} ${h.best.book}` : "—"}</td>
              <td>{h.score && <span className="muted">{h.score} · </span>}{STATUS[h.status] ?? h.status}</td>
              <td className={`num ${(h.profit_min ?? 0) > 0 ? "pos" : (h.profit_min ?? 0) < 0 ? "neg" : ""}`}>{units(h.profit_min)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Historico() {
  const { summary, items } = history;
  const t = summary.total;
  const sorted = [...items].sort((a, b) => b.kickoff.localeCompare(a.kickoff));
  const isGoals = (h: HistoryItem) => h.market === "ou" || h.market === "btts";
  const goals = sorted.filter(isGoals);
  const old = sorted.filter((h) => !isGoals(h));
  const prev = summary.previous;
  return (
    <>
      <h1>Histórico dos alertas de golos</h1>
      <p className="muted">
        Cada alerta fica registado na primeira vez que aparece e é resolvido depois do jogo. O rendimento assume 1 unidade por aposta,
        à odd mínima e à melhor odd encontrada. Os alertas vetados não contam no total.
      </p>
      <div className="grid">
        <div className="card stat"><div className="k">Apostas resolvidas</div><div className="v">{t.n}</div><div className="small muted">{summary.pending} pendentes</div></div>
        <div className="card stat"><div className="k">Taxa de acerto</div><div className="v">{pct(t.hit, 0)}</div><div className="small muted">odd média {odd(t.avg_odd)}</div></div>
        <div className="card stat"><div className="k">Lucro (odd mínima)</div><div className={`v ${(t.profit_min ?? 0) >= 0 ? "pos" : "neg"}`}>{units(t.profit_min)}</div><div className="small muted">rendimento {signedPct(t.roi_min)}</div></div>
        <div className="card stat"><div className="k">Lucro (melhor odd)</div><div className={`v ${(t.profit_best ?? 0) >= 0 ? "pos" : "neg"}`}>{units(t.profit_best)}</div><div className="small muted">rendimento {signedPct(t.roi_best)}</div></div>
      </div>
      <div className="notice info">Com poucas apostas, o resultado é quase só sorte. São precisas várias centenas para tirar conclusões.</div>
      <div className="card"><h3>Lucro acumulado (odd mínima)</h3><EquityCurve points={summary.curve} /></div>
      <div className="grid wide">
        <AggTable title="Por competição" rows={summary.by_comp} label={compLabel} />
        <AggTable title="Por tipo" rows={summary.by_side} label={(k) => SIDE[k] ?? k} />
        <AggTable title="Pelo veredito do analista" rows={summary.by_verdict} label={(k) => VERDICT_LABEL[k] ?? "Sem análise"} />
      </div>
      <h2>Todos os alertas</h2>
      <Bets items={goals} />
      {old.length > 0 && (
        <>
          <h2>Antes do foco em golos</h2>
          <p className="muted">
            Até 21 de dezembro de 2026 o site também sugeria apostas no resultado do jogo. As {prev.n} já resolvidas deram {units(prev.profit_min)} ({signedPct(prev.roi_min)}),
            sem contar as vetadas. Ficam aqui para o registo ser completo.
          </p>
          <details>
            <summary className="muted">Ver as apostas antigas ({old.length})</summary>
            <div style={{ marginTop: 10 }}><Bets items={old} /></div>
          </details>
        </>
      )}
    </>
  );
}
