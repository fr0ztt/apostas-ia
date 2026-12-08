import Link from "next/link";
import { AnalysisBlock } from "@/components/Analysis";
import { Stake } from "@/components/Bankroll";
import PickTable from "@/components/PickTable";
import { VERDICT_BADGE, VERDICT_LABEL, compLabel, fmtDateTime, history, matches, meta, odd, pct, picks, signedPct } from "@/lib/data";

export default function Home() {
  const t = history.summary.total;
  const highlights = picks.highlights ?? [];
  const byId = Object.fromEntries(matches.map((m) => [m.id, m]));
  const range = meta.odds_range ?? [1.4, 3.2];
  const others = picks.value.filter((p) => p.verdict !== "veto" && !highlights.some((h) => h.id === p.id && h.key === p.key));
  return (
    <>
      <h1>Destaques do dia</h1>
      <div className="notice info">
        <b>Como usar:</b> cada aposta tem uma <b>odd mínima</b>. Abre a tua casa ({meta.user_books.join(", ")}): se ela pagar
        <b> essa odd ou mais</b>, aposta; se pagar menos, não. Só mostramos apostas com odds entre {odd(range[0])} e {odd(range[1])}.
        Cada aposta tem a análise do jogo por trás: estatísticas, notícias e a abordagem provável de cada equipa.
      </div>

      {highlights.length === 0 ? (
        <div className="card muted">
          Hoje não há apostas com valor dentro do intervalo de odds. Não apostar também é uma decisão: o modelo só sugere quando o preço compensa.
        </div>
      ) : (
        highlights.map((p) => {
          const m = byId[p.id];
          return (
            <div key={p.id + p.key} className="card highlight">
              <div className="row space">
                <div className="small muted">{fmtDateTime(p.kickoff)} · {compLabel(p.comp)}</div>
                {p.verdict && <span className={`badge ${VERDICT_BADGE[p.verdict]}`}>{VERDICT_LABEL[p.verdict]} pelo analista</span>}
              </div>
              <h3><Link href={`/jogo/${p.id}/`}>{p.home} – {p.away}</Link></h3>
              <div className="bet">{p.label}</div>
              <div className="row small" style={{ gap: 18, flexWrap: "wrap" }}>
                <span>Odd mínima <span className="min-odd">{odd(p.min_odd)}</span></span>
                <span>Probabilidade {pct(p.p)}</span>
                {p.best && <span>Melhor odd {odd(p.best.odd)} ({p.best.book})</span>}
                {p.ref && <span>{p.ref.book.replace(" (FR)", "")}: {odd(p.ref.odd)}</span>}
                <span className="pos">Vantagem {signedPct(p.edge)}</span>
                <span>Stake <Stake fraction={p.kelly_min} /></span>
              </div>
              {p.verdict_reason && <p className="small"><b>Veredito:</b> {p.verdict_reason}</p>}
              {m?.analysis && <AnalysisBlock a={m.analysis} home={m.home} away={m.away} full={false} />}
              <Link href={`/jogo/${p.id}/`} className="small">Análise completa e estatísticas →</Link>
            </div>
          );
        })
      )}

      <div className="grid">
        <div className="card stat"><div className="k">Jogos analisados</div><div className="v">{matches.length}</div><div className="small muted">próximos 7 dias</div></div>
        <div className="card stat"><div className="k">Apostas de valor</div><div className="v">{picks.value.filter((p) => p.verdict !== "veto").length}</div><div className="small muted">odds {odd(range[0])}–{odd(range[1])}</div></div>
        <div className="card stat"><div className="k">Mais prováveis</div><div className="v">{picks.safe.length}</div><div className="small muted">probabilidade ≥ 70%</div></div>
        <div className="card stat">
          <div className="k">Rendimento real</div>
          <div className={`v ${t.roi_min != null ? (t.roi_min >= 0 ? "pos" : "neg") : ""}`}>{t.n ? signedPct(t.roi_min) : "—"}</div>
          <div className="small muted">{t.n ? `${t.n} apostas resolvidas` : `${history.summary.pending} à espera de resultado`}</div>
        </div>
      </div>

      {others.length > 0 && (
        <>
          <div className="row space"><h2>Outras apostas de valor</h2><Link href="/valor/">Ver todas →</Link></div>
          <PickTable picks={others} mode="value" limit={10} />
        </>
      )}
      <div className="row space"><h2>Mais prováveis</h2><Link href="/provaveis/">Ver todas →</Link></div>
      <PickTable picks={picks.safe} mode="safe" limit={5} />
    </>
  );
}
