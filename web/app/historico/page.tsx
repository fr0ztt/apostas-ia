import EquityCurve from "@/components/EquityCurve";
import { MARKET_NAMES, VERDICT_BADGE, VERDICT_LABEL, compLabel, fmtDateTime, history, odd, pct, signedPct } from "@/lib/data";
import type { Agg } from "@/lib/data";

export const metadata = { title: "Histórico — Apostas IA" };

const STATUS: Record<string, string> = {
  pendente: "À espera", ganha: "Ganha", perdida: "Perdida", "meia ganha": "Meia ganha",
  "meia perdida": "Meia perdida", devolvida: "Devolvida", "sem resultado": "Sem resultado",
};

function AggTable({ title, rows, label }: { title: string; rows: Record<string, Agg>; label: (k: string) => string }) {
  const keys = Object.keys(rows).sort((a, b) => rows[b].n - rows[a].n);
  if (!keys.length) return null;
  return (
    <div className="card">
      <h3>{title}</h3>
      <table>
        <thead><tr><th></th><th className="num">Apostas</th><th className="num">Acerto</th><th className="num">Rend. odd mínima</th><th className="num">Rend. melhor odd</th></tr></thead>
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

const units = (x: number | null | undefined) => (x == null ? "—" : `${x >= 0 ? "+" : ""}${x.toFixed(2)} u`);

export default function Historico() {
  const { summary, items } = history;
  const t = summary.total;
  const sorted = [...items].sort((a, b) => b.kickoff.localeCompare(a.kickoff));
  return (
    <>
      <h1>Histórico e rendimento</h1>
      <p className="muted">
        Cada aposta de valor fica registada na primeira vez que aparece, com a odd mínima desse momento, e é resolvida automaticamente
        depois do jogo. O rendimento assume 1 unidade por aposta, à odd mínima (o pior caso em que ainda apostarias) e à melhor odd encontrada.
      </p>
      <div className="grid">
        <div className="card stat"><div className="k">Apostas resolvidas</div><div className="v">{t.n}</div><div className="small muted">{summary.pending} pendentes</div></div>
        <div className="card stat"><div className="k">Taxa de acerto</div><div className="v">{pct(t.hit, 0)}</div><div className="small muted">odd média {odd(t.avg_odd)}</div></div>
        <div className="card stat"><div className="k">Lucro (odd mínima)</div><div className={`v ${(t.profit_min ?? 0) >= 0 ? "pos" : "neg"}`}>{units(t.profit_min)}</div><div className="small muted">rendimento {signedPct(t.roi_min)}</div></div>
        <div className="card stat"><div className="k">Lucro (melhor odd)</div><div className={`v ${(t.profit_best ?? 0) >= 0 ? "pos" : "neg"}`}>{units(t.profit_best)}</div><div className="small muted">rendimento {signedPct(t.roi_best)}</div></div>
      </div>
      <div className="notice info">Poucas dezenas de apostas dizem muito pouco: mesmo com vantagem real, são precisas várias centenas para o resultado se aproximar do esperado.</div>
      <div className="card"><h3>Lucro acumulado (odd mínima)</h3><EquityCurve points={summary.curve} /></div>
      <div className="grid">
        <AggTable title="Por competição" rows={summary.by_comp} label={compLabel} />
        <AggTable title="Por mercado" rows={summary.by_market} label={(k) => MARKET_NAMES[k] ?? k} />
      </div>
      {summary.by_verdict && Object.keys(summary.by_verdict).length > 0 && (
        <div className="grid">
          <AggTable title="Pelo veredito do analista" rows={summary.by_verdict} label={(k) => VERDICT_LABEL[k] ?? "Sem análise"} />
          {summary.highlights && summary.highlights.n > 0 && (
            <AggTable title="Destaques do dia" rows={{ destaques: summary.highlights }} label={() => "Destaques"} />
          )}
        </div>
      )}
      <p className="small muted">As apostas vetadas não contam no rendimento principal: são registadas à parte para sabermos se o veto do analista ajuda ou atrapalha.</p>
      <h2>Todas as apostas</h2>
      {sorted.length === 0 ? <div className="card muted">Ainda não há apostas registadas.</div> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Jogo</th><th>Aposta</th><th className="num">Odd mínima</th><th className="num">Melhor</th><th className="num">Vantagem</th><th>Resultado</th><th className="num">Lucro</th></tr></thead>
            <tbody>
              {sorted.map((h) => (
                <tr key={h.pick_id}>
                  <td className="teams"><div className="small muted">{fmtDateTime(h.kickoff)} · {compLabel(h.comp)}</div>{h.home} – {h.away}</td>
                  <td>
                    {h.label}{" "}
                    {h.highlight && <span className="badge green">Destaque</span>}{" "}
                    {h.verdict && <span className={`badge ${VERDICT_BADGE[h.verdict]}`} title={h.verdict_reason ?? ""}>{VERDICT_LABEL[h.verdict]}</span>}
                  </td>
                  <td className="num">{odd(h.min_odd)}</td>
                  <td className="num">{h.best ? `${odd(h.best.odd)} ${h.best.book}` : "—"}</td>
                  <td className="num">{signedPct(h.edge)}</td>
                  <td>{h.score && <span className="muted">{h.score} · </span>}{STATUS[h.status] ?? h.status}</td>
                  <td className={`num ${(h.profit_min ?? 0) > 0 ? "pos" : (h.profit_min ?? 0) < 0 ? "neg" : ""}`}>{h.profit_min != null ? h.profit_min.toFixed(2) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
