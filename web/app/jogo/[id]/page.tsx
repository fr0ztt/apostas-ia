import Link from "next/link";
import { notFound } from "next/navigation";
import { AnalysisBlock, ContextCards } from "@/components/Analysis";
import { Stake } from "@/components/Bankroll";
import { VERDICT_BADGE, VERDICT_LABEL, compLabel, fmtDateTime, matches, odd, pct, signedPct } from "@/lib/data";
import type { Entry } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  // O export estático exige pelo menos uma página; "_" serve de marcador quando não há jogos.
  return matches.length ? matches.map((m) => ({ id: m.id })) : [{ id: "_" }];
}

export default async function Jogo({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const m = matches.find((x) => x.id === id);
  if (!m) notFound();

  const groups = new Map<string, Entry[]>();
  for (const e of m.entries) groups.set(e.group, [...(groups.get(e.group) ?? []), e]);
  const s = m.model.strength;

  return (
    <>
      <p className="small muted"><Link href="/jogos/">← Jogos</Link> · {compLabel(m.comp)} · {fmtDateTime(m.kickoff)}</p>
      <h1>{m.home} – {m.away}</h1>
      <div className="grid">
        {m.model.xg && (
          <div className="card stat"><div className="k">Golos esperados (modelo)</div><div className="v">{m.model.xg[0].toFixed(2)} – {m.model.xg[1].toFixed(2)}</div></div>
        )}
        {m.model.corners && (
          <div className="card stat"><div className="k">Cantos esperados</div><div className="v">{m.model.corners[0].toFixed(1)} – {m.model.corners[1].toFixed(1)}</div></div>
        )}
        {m.model.elo && (
          <div className="card stat"><div className="k">Força (Elo)</div><div className="v">{m.model.elo[0].toFixed(0)} – {m.model.elo[1].toFixed(0)}</div>
            <div className="small muted">{m.model.elo_source}</div></div>
        )}
        {s && (
          <div className="card stat"><div className="k">Ataque / defesa vs média da liga</div>
            <div className="small">{m.home}: ataque {signedPct(Math.exp(s.home.att) - 1, 0)}, defesa {signedPct(1 - Math.exp(-s.home.def), 0)}</div>
            <div className="small">{m.away}: ataque {signedPct(Math.exp(s.away.att) - 1, 0)}, defesa {signedPct(1 - Math.exp(-s.away.def), 0)}</div></div>
        )}
      </div>
      {!m.has_pinnacle && (
        <div className="notice">Ainda não há odd de referência da Pinnacle para este jogo: os valores abaixo vêm só do modelo e servem de indicação.</div>
      )}
      <section className="card">
        <h2>Leitura do jogo</h2>
        {m.analysis ? (
          <AnalysisBlock a={m.analysis} home={m.home} away={m.away} />
        ) : (
          <p className="muted">A leitura deste jogo aparece até 48 h antes do início, com as notícias mais recentes (lesões, onzes, rotação).</p>
        )}
      </section>
      {m.context && (m.context.home || m.context.away) && (
        <section>
          <h2>Estatísticas</h2>
          <ContextCards ctx={m.context} home={m.home} away={m.away} />
        </section>
      )}
      <h2>Mercados</h2>
      {m.odds_at && <p className="small muted">Odds recolhidas: {fmtDateTime(m.odds_at)}. Podem ter mudado desde então.</p>}
      {Array.from(groups.entries()).map(([g, es]) => (
        <section key={g}>
          <h3>{g}</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Aposta</th>
                  <th className="num">Prob.</th>
                  <th className="num" title="Probabilidade do nosso modelo">Modelo</th>
                  <th className="num">Odd justa</th>
                  <th className="num">Odd mínima</th>
                  <th className="num">Betclic/888</th>
                  <th className="num">Melhor casa</th>
                  <th className="num">Vantagem</th>
                  <th className="num">Stake</th>
                </tr>
              </thead>
              <tbody>
                {es.map((e) => (
                  <tr key={e.key} className={e.value ? "value" : ""}>
                    <td>{e.label}{" "}
                      {m.analysis?.apostas[e.key] && (
                        <span className={`badge ${VERDICT_BADGE[m.analysis.apostas[e.key].veredito]}`} title={m.analysis.apostas[e.key].razao}>
                          {VERDICT_LABEL[m.analysis.apostas[e.key].veredito]}
                        </span>
                      )}
                      {e.source === "modelo" && <span className="badge blue" title="Sem odd de referência: estimativa do modelo, não validada no backtest">modelo</span>}</td>
                    <td className="num">{pct(e.p ?? e.p_model)}</td>
                    <td className="num muted">{pct(e.p_model)}</td>
                    <td className="num">{odd(e.fair)}</td>
                    <td className="num">{e.min_odd ? <span className="min-odd">{odd(e.min_odd)}</span> : "—"}</td>
                    <td className="num">{e.ref ? `${odd(e.ref.odd)} ${e.ref.book.replace(" (FR)", "")}` : "—"}</td>
                    <td className="num">{e.best ? `${odd(e.best.odd)} ${e.best.book}` : "—"}</td>
                    <td className={`num ${e.edge != null ? (e.edge > 0 ? "pos" : "neg") : ""}`}>{signedPct(e.edge)}</td>
                    <td className="num">{e.value ? <Stake fraction={e.kelly_min} /> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </>
  );
}
