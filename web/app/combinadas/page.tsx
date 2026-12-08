import Link from "next/link";
import { Stake } from "@/components/Bankroll";
import { compLabel, fmtDateTime, odd, pct, picks, signedPct } from "@/lib/data";

export const metadata = { title: "Combinadas — Apostas IA" };

export default function Combinadas() {
  return (
    <>
      <h1>Combinadas sugeridas</h1>
      <p className="muted">
        Combinações de 2 a 4 apostas de valor, de jogos diferentes. A odd mínima da combinada é o produto das odds mínimas de cada
        seleção. Combinadas têm muito mais variância: a stake sugerida é pequena de propósito.
      </p>
      {picks.combos.length === 0 && <div className="card muted">Não há apostas de valor suficientes para combinar neste momento.</div>}
      <div className="grid">
        {picks.combos.map((c, i) => (
          <div key={i} className="card">
            <div className="row space">
              <h3>{c.legs.length} seleções</h3>
              <span className="badge green">valor esperado {signedPct(c.ev)}</span>
            </div>
            <ol>
              {c.legs.map((l) => (
                <li key={l.id}>
                  <div className="small muted">{fmtDateTime(l.kickoff)} · {compLabel(l.comp)}</div>
                  <Link href={`/jogo/${l.id}/`}>{l.home} – {l.away}</Link>: <b>{l.label}</b>
                  <div className="small">odd mínima <span className="min-odd">{odd(l.min_odd)}</span> · probabilidade {pct(l.p)}
                    {l.best && <> · melhor {odd(l.best.odd)} ({l.best.book})</>}</div>
                </li>
              ))}
            </ol>
            <div className="row space">
              <div>Odd mínima total: <span className="min-odd">{odd(c.min_odd)}</span></div>
              <div className="small muted">probabilidade {pct(c.p)}</div>
            </div>
            <div className="small">Stake sugerida: <Stake fraction={c.kelly} /></div>
          </div>
        ))}
      </div>
    </>
  );
}
