import Link from "next/link";
import { compLabel, dayKey, fmtDay, fmtTime, matches, num, pct } from "@/lib/data";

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
      <p className="muted">Todos os jogos dos próximos 7 dias. A leitura de cada jogo aparece até 48 h antes do início. Abre um jogo para ver a leitura completa, as estatísticas e as odds mínimas.</p>
      {matches.length === 0 && <div className="card muted">Não há jogos nos próximos dias.</div>}
      {Array.from(byDay.entries()).map(([day, ms]) => (
        <section key={day} className="card">
          <h3>{fmtDay(day + "T12:00:00Z")}</h3>
          {ms.map((m) => {
            const hasAlert = m.entries.some((e) => e.value && m.analysis?.apostas[e.key]?.veredito !== "veto");
            const over = m.entries.find((e) => e.key === "ou|2.5|over");
            const btts = m.entries.find((e) => e.key === "btts|sim");
            return (
              <div key={m.id} className="match-row">
                <span className="muted small">{fmtTime(m.kickoff)}</span>
                <span className="small">{compLabel(m.comp)}</span>
                <Link href={`/jogo/${m.id}/`} className="teams">{m.home} – {m.away}</Link>
                <span>
                  {hasAlert && <span className="badge green">alerta</span>}
                  {m.goals.source !== "pinnacle" && <span className="badge amber">ainda sem odds</span>}
                </span>
                <p className="match-read small">
                  {m.goals.total != null && (
                    <span className="muted">
                      {num(m.goals.total, 1)} golos esperados{over && <> · mais de 2,5: {pct(over.p, 0)}</>}{btts && <> · ambas marcam: {pct(btts.p, 0)}</>} ·{" "}
                    </span>
                  )}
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
