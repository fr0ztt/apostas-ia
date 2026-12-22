import Link from "next/link";
import { notFound } from "next/navigation";
import { AnalysisBlock, ContextCards } from "@/components/Analysis";
import { VERDICT_BADGE, VERDICT_LABEL, compLabel, fmtDateTime, matches, num, odd, pct } from "@/lib/data";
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

  const g = m.goals;
  const priced = g.source === "pinnacle";
  const groups = new Map<string, Entry[]>();
  for (const e of m.entries) groups.set(e.group, [...(groups.get(e.group) ?? []), e]);
  const top = Math.max(...(g.dist ?? [1]));

  return (
    <>
      <p className="small muted"><Link href="/jogos/">← Jogos</Link> · {compLabel(m.comp)} · {fmtDateTime(m.kickoff)}</p>
      <h1>{m.home} – {m.away}</h1>
      {g.source === null && <div className="notice">Ainda não há odds nem dados suficientes para prever os golos deste jogo.</div>}
      {g.source === "modelo" && (
        <div className="notice">Ainda não há odds de referência para este jogo. As probabilidades vêm só do Poisson, por isso não há odd mínima.</div>
      )}
      {g.dist && (
        <section className="card">
          <h2 style={{ marginTop: 0 }}>Quantos golos esperar</h2>
          <p>
            <b>{num(g.total, 1)} golos</b> em média{g.xg && <> ({m.home} {num(g.xg[0], 1)}, {m.away} {num(g.xg[1], 1)})</>}.
          </p>
          <div className="dist" role="img" aria-label={g.dist.map((p, i) => `${i === 6 ? "6 ou mais" : i} golos: ${pct(p, 0)}`).join(", ")}>
            {g.dist.map((p, i) => (
              <div key={i}>
                {pct(p, 0)}
                <div className="bar" style={{ height: `${(p / top) * 100}px` }} />
                <span className="muted">{i === 6 ? "6+" : i}</span>
              </div>
            ))}
          </div>
          <p className="small muted">Probabilidade de cada número de golos no jogo.</p>
        </section>
      )}
      {m.entries.length > 0 && (
        <>
          <h2>{priced ? "Odds mínimas" : "Probabilidades"}</h2>
          {priced && <p className="small muted">Aposta só se a tua casa pagar a odd mínima ou mais. Odds recolhidas: {fmtDateTime(m.odds_at!)}. Podem ter mudado.</p>}
          {Array.from(groups.entries()).map(([name, es]) => (
            <section key={name}>
              <h3>{name}</h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Aposta</th><th className="num">Prob.</th>
                      {priced && <th className="num">Odd mínima</th>}
                      <th className="num">Odd justa</th>
                      {priced && <><th className="num">Melhor odd encontrada</th><th className="num">Só Poisson</th></>}
                    </tr>
                  </thead>
                  <tbody>
                    {es.map((e) => {
                      const v = m.analysis?.apostas[e.key];
                      return (
                        <tr key={e.key} className={e.value && v?.veredito !== "veto" ? "value" : ""}>
                          <td>
                            {e.label}{" "}
                            {e.line != null && e.line % 1 !== 0.5 && <span className="badge">asiática</span>}{" "}
                            {v && <span className={`badge ${VERDICT_BADGE[v.veredito]}`} title={v.razao}>{VERDICT_LABEL[v.veredito]}</span>}
                          </td>
                          <td className="num">{pct(e.p, 0)}</td>
                          {priced && <td className="num"><span className="min-odd">{odd(e.min_odd)}</span></td>}
                          <td className="num">{odd(e.fair)}</td>
                          {priced && (
                            <>
                              <td className="num">{e.best ? <>{odd(e.best.odd)} <span className="muted small">{e.best.book}</span></> : "—"}</td>
                              <td className="num muted">{pct(e.p_model, 0)}</td>
                            </>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          ))}
        </>
      )}
      <h2>Leitura do jogo</h2>
      <section className="card">
        {m.analysis ? (
          <AnalysisBlock a={m.analysis} home={m.home} away={m.away} />
        ) : (
          <p className="muted">A leitura deste jogo aparece até 48 h antes do início, com as notícias mais recentes.</p>
        )}
      </section>
      {m.context && (m.context.home || m.context.away) && (
        <section>
          <h2>Estatísticas</h2>
          <ContextCards ctx={m.context} home={m.home} away={m.away} />
        </section>
      )}
    </>
  );
}
