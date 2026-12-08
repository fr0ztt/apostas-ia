import Link from "next/link";
import { compLabel, dayKey, fmtDay, fmtTime, matches } from "@/lib/data";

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
      <p className="muted">Todos os jogos dos próximos dias, com os golos esperados do modelo. Clica num jogo para ver todos os mercados.</p>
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
                <span className="small muted">{m.model.xg ? `golos esperados ${m.model.xg[0].toFixed(2)} – ${m.model.xg[1].toFixed(2)}` : "sem modelo"}</span>
                <span>
                  {nValue > 0 && <span className="badge green">{nValue} com valor</span>}
                  {!m.has_pinnacle && <span className="badge amber">sem odd de referência</span>}
                </span>
              </div>
            );
          })}
        </section>
      ))}
    </>
  );
}
