// Análise do jogo (IA ou automática) e contexto estatístico das duas equipas. Componentes de servidor.
import type { Analysis, MatchContext, TeamContext } from "@/lib/data";
import { analystLabel, fmtDateTime } from "@/lib/format";

function Side({ name, s }: { name: string; s: Analysis["casa"] }) {
  if (!s || (!s.momento && !s.estilo && !s.abordagem)) return null;
  return (
    <div>
      <h4>{name}</h4>
      {s.momento && <p><b>Momento:</b> {s.momento}</p>}
      {s.estilo && <p><b>Estilo:</b> {s.estilo}</p>}
      {s.abordagem && <p><b>Abordagem a este jogo:</b> {s.abordagem}</p>}
    </div>
  );
}

export function AnalysisBlock({ a, home, away, full = true }: { a: Analysis; home: string; away: string; full?: boolean }) {
  const team = (e: string) => (e === "casa" ? home : e === "fora" ? away : "Jogo");
  return (
    <div className="analysis">
      <p>{a.resumo}</p>
      {full && (
        <>
          <div className="two-col">
            <Side name={home} s={a.casa} />
            <Side name={away} s={a.fora} />
          </div>
          {a.chaves.length > 0 && (
            <>
              <h4>Fatores decisivos</h4>
              <ul>{a.chaves.map((c, i) => <li key={i}>{c}</li>)}</ul>
            </>
          )}
          {a.noticias.length > 0 && (
            <>
              <h4>Notícias relevantes</h4>
              <ul>{a.noticias.map((n, i) => <li key={i}><b>{team(n.equipa)}:</b> {n.texto}</li>)}</ul>
            </>
          )}
          {a.links && a.links.length > 0 && (
            <details>
              <summary className="small muted">Fontes ({a.links.length} notícias lidas)</summary>
              <ul className="small">
                {a.links.map((l, i) => (
                  <li key={i}><a href={l.link} target="_blank" rel="noopener noreferrer nofollow">{l.title}</a> <span className="muted">— {l.source}{l.date ? `, ${l.date}` : ""}</span></li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}
      <p className="small muted">
        {analystLabel(a.source)} · {fmtDateTime(a.created)}
        {a.source !== "automatico" && <> · informação disponível: {"●".repeat(a.confianca)}{"○".repeat(5 - a.confianca)}</>}
      </p>
    </div>
  );
}

const n = (x: number | null | undefined, d = 1) => (x == null ? "—" : x.toFixed(d));

function TeamCard({ c, name }: { c: TeamContext | null; name: string }) {
  if (!c) return <div className="card"><h3>{name}</h3><p className="muted small">Sem dados da liga desta equipa no nosso histórico.</p></div>;
  const l = c.last10;
  return (
    <div className="card">
      <h3>{name}</h3>
      {c.table && <p className="small">{c.table.pos}.º de {c.table.of} na {c.league} · {c.table.pts} pts · {c.table.v}V {c.table.e}E {c.table.d}D · golos {c.table.gm}-{c.table.gs}</p>}
      <p className="small">
        Forma:{" "}
        {c.form.map((f, i) => (
          <span key={i} className={`form-chip ${f.res}`} title={`${f.date} ${f.venue === "C" ? "vs" : "@"} ${f.opp} ${f.score}`}>{f.res}</span>
        ))}
        <span className="muted"> (mais recente à esquerda)</span>
      </p>
      <table>
        <tbody>
          <tr><td>Golos marcados / sofridos</td><td className="num">{n(l.gm)} / {n(l.gs)}</td></tr>
          <tr><td>Remates (à baliza)</td><td className="num">{n(l.remates)} ({n(l.remates_baliza)})</td></tr>
          <tr><td>Remates sofridos (à baliza)</td><td className="num">{n(l.remates_contra)} ({n(l.remates_baliza_contra)})</td></tr>
          <tr><td>Cantos a favor / contra</td><td className="num">{n(l.cantos)} / {n(l.cantos_contra)}</td></tr>
          <tr><td>Jogos com +2.5 golos</td><td className="num">{l.over25 == null ? "—" : `${Math.round(l.over25 * 100)}%`}</td></tr>
          <tr><td>Ambas marcam</td><td className="num">{l.ambas_marcam == null ? "—" : `${Math.round(l.ambas_marcam * 100)}%`}</td></tr>
          <tr><td>{c.venue.label === "em casa" ? "Em casa" : "Fora"} (últimos {c.venue.j})</td><td className="num">{c.venue.v}V {c.venue.e}E {c.venue.d}D · {n(c.venue.gm)}-{n(c.venue.gs)}</td></tr>
          <tr><td>Dias de descanso</td><td className="num">{c.rest_days}</td></tr>
        </tbody>
      </table>
      <p className="small muted">Médias dos últimos 10 jogos da liga.</p>
    </div>
  );
}

export function ContextCards({ ctx, home, away }: { ctx: MatchContext; home: string; away: string }) {
  return (
    <>
      <div className="two-col">
        <TeamCard c={ctx.home} name={home} />
        <TeamCard c={ctx.away} name={away} />
      </div>
      {ctx.h2h.length > 0 && (
        <p className="small">
          <b>Confrontos diretos:</b> {ctx.h2h.map((h) => `${h.date.slice(0, 4)} ${h.home} ${h.score} ${h.away}`).join(" · ")}
        </p>
      )}
    </>
  );
}
