import Link from "next/link";
import { AnalysisBlock } from "@/components/Analysis";
import { Stake } from "@/components/Bankroll";
import GoalTable from "@/components/GoalTable";
import type { GoalRow } from "@/components/GoalTable";
import { VERDICT_BADGE, VERDICT_LABEL, alerts, compLabel, fmtDateTime, history, matches, meta, odd, pct, signedPct } from "@/lib/data";
import type { Alert } from "@/lib/data";

const COLS: [string, string][] = [
  ["ou|1.5|over", "Mais 1,5"], ["ou|2.5|over", "Mais 2,5"], ["ou|2.5|under", "Menos 2,5"],
  ["ou|3.5|under", "Menos 3,5"], ["btts|sim", "Ambas marcam"],
];

function AlertCard({ a }: { a: Alert }) {
  const m = matches.find((x) => x.id === a.id);
  const vetoed = a.verdict === "veto";
  return (
    <div className={`card ${vetoed ? "" : "highlight"}`}>
      <div className="row space">
        <div className="small muted">{fmtDateTime(a.kickoff)} · {compLabel(a.comp)}</div>
        {a.verdict && <span className={`badge ${VERDICT_BADGE[a.verdict]}`}>{VERDICT_LABEL[a.verdict]} pelo analista</span>}
      </div>
      <h3><Link href={`/jogo/${a.id}/`}>{a.home} – {a.away}</Link></h3>
      <div className="bet">{a.label}</div>
      <div className="row small" style={{ gap: 18 }}>
        <span>Odd mínima <span className="min-odd">{odd(a.min_odd)}</span></span>
        <span>Probabilidade {pct(a.p, 0)}</span>
        {a.best && <span>{a.best.book} paga {odd(a.best.odd)} <span className="pos">({signedPct(a.edge)} face ao preço justo)</span></span>}
        {!vetoed && <span>Stake <Stake fraction={a.kelly_min} /></span>}
      </div>
      {a.verdict_reason && <p className="small"><b>Veredito:</b> {a.verdict_reason}</p>}
      {!vetoed && m?.analysis && <AnalysisBlock a={m.analysis} home={m.home} away={m.away} full={false} />}
    </div>
  );
}

export default function Home() {
  const ok = alerts.filter((a) => a.verdict !== "veto");
  const vetoed = alerts.filter((a) => a.verdict === "veto");
  const t = history.summary.total;
  const rows: GoalRow[] = matches.filter((m) => m.goals.source === "pinnacle").map((m) => ({
    id: m.id, comp: m.comp, kickoff: m.kickoff, home: m.home, away: m.away, total: m.goals.total ?? null,
    cells: COLS.map(([k]) => {
      const e = m.entries.find((x) => x.key === k);
      return e ? { p: e.p, min: e.min_odd } : null;
    }),
  }));
  return (
    <>
      <h1>Alertas de golos</h1>
      {ok.length === 0 ? (
        <div className="card">
          <b>Sem alertas neste momento.</b> Nenhuma casa que acompanhamos paga a odd mínima. É normal haver dias sem nenhum.
        </div>
      ) : (
        <div className="stack">{ok.map((a) => <AlertCard key={a.id + a.key} a={a} />)}</div>
      )}
      {vetoed.length > 0 && (
        <details style={{ marginTop: 12 }}>
          <summary className="muted">Vetados pelo analista ({vetoed.length})</summary>
          <div className="stack" style={{ marginTop: 10 }}>{vetoed.map((a) => <AlertCard key={a.id + a.key} a={a} />)}</div>
        </details>
      )}
      <p className="small muted" style={{ marginTop: 12 }}>
        Alertas desde o início: {t.n} resolvidos{t.n ? `, rendimento ${signedPct(t.roi_min)}` : ""}. <Link href="/historico/">Ver histórico</Link>
      </p>

      <h2>Odds mínimas dos próximos jogos</h2>
      <p className="muted">
        A percentagem é a probabilidade. O número verde é a <b>odd mínima</b>: compara-o com a odd da tua casa ({meta.user_books.join(", ")}).
        Só vale a pena se ela pagar isso ou mais, e mesmo assim não há garantia de lucro.
      </p>
      {rows.length ? <GoalTable rows={rows} cols={COLS.map(([, l]) => l)} /> : <div className="card muted">Ainda não há odds para os próximos jogos.</div>}
    </>
  );
}
