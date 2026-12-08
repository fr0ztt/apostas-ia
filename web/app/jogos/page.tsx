import Link from "next/link";
import { compLabel, dayKey, fmtDay, fmtTime, matches } from "@/lib/data";

// Primeira frase da leitura do jogo (para a lista).
function firstSentence(t: string): string {
  const m = t.match(/^.+?[.!?](?=\s|$)/);
  return (m ? m[0] : t).slice(0, 220);
}

export const metadata = { title: "Jogos — Apostas IA" };

export default function Jogos() {
  const byDay = new Map<string, typeof matches>();
  for (const m of [...matches].sort((a, b) => a.kickoff.localeCompare(b.kickoff))) {
    const k = dayKey(m.kickoff);
    byDay.set(k, [...(byDay.get(k) ?? []), m]);
  }
  return (
    <>
      <h1>Jogos</h1>
      <p className="muted">Todos os jogos dos próximos dias. Cada jogo tem uma leitura (como cada equipa entra, momento, notícias) até 48 h antes do início. Clica num jogo para ver a leitura completa, as estatísticas e todos os mercados.</p>
      {matches.length === 0 && <div className="card muted">Não há jogos nos próximos dias.</div>}
      {Array.from(byDay.entries()).map(([day, ms]) => (
        <section key={day} className="card">
          <h3>{fmtDay(day + "T12:00:00Z")}</h3>
          {ms.map((m) => {
            const nValue = m.entries.filter((e) => e.value).length;
            return (
              <div key={m.id} className="match-row">
                <span className="muted small">{fmtTime(m.kickoff)}</span>
                <span className="small">{compLabel(m.comp)}</span>
                <Link href={`/jogo/${m.id}/`} className="teams">{m.home} – {m.away}</Link>
                <span>
                  {nValue > 0 && <span className="badge green">{nValue} com valor</span>}
                  {!m.has_pinnacle && <span className="badge amber">sem odd de referência</span>}
                </span>
                <p className="match-read small">
                  {m.model.xg && <span className="muted">Golos esperados {m.model.xg[0].toFixed(2)} – {m.model.xg[1].toFixed(2)} · </span>}
                  {m.analysis ? (
                    <>{firstSentence(m.analysis.resumo)} <Link href={`/jogo/${m.id}/`}>Ler mais →</Link>
                      {m.analysis.source === "automatico" && <span className="muted"> (leitura automática)</span>}</>
                  ) : (
                    <span className="muted">Leitura disponível até 48 h antes do jogo.</span>
                  )}
                </p>
              </div>
            );
          })}
        </section>
      ))}
    </>
  );
}
