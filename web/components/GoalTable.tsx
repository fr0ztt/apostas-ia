"use client";
// Probabilidades de golos e odds mínimas de vários jogos, com filtros por competição e dia.
import Link from "next/link";
import { useState } from "react";
import { compLabel, dayKey, fmtDateTime, fmtDay, num, odd, pct } from "@/lib/format";

export type GoalRow = {
  id: string; comp: string; kickoff: string; home: string; away: string; total: number | null;
  cells: ({ p: number; min: number | null } | null)[];
};

export default function GoalTable({ rows, cols }: { rows: GoalRow[]; cols: string[] }) {
  const [comp, setComp] = useState("");
  const [day, setDay] = useState("");
  const comps = Array.from(new Set(rows.map((r) => r.comp)));
  const days = Array.from(new Set(rows.map((r) => dayKey(r.kickoff)))).sort();
  const shown = rows.filter((r) => (!comp || r.comp === comp) && (!day || dayKey(r.kickoff) === day));
  return (
    <>
      <div className="filters">
        <select aria-label="Competição" value={comp} onChange={(e) => setComp(e.target.value)}>
          <option value="">Todas as competições</option>
          {comps.map((c) => <option key={c} value={c}>{compLabel(c)}</option>)}
        </select>
        <select aria-label="Dia" value={day} onChange={(e) => setDay(e.target.value)}>
          <option value="">Todos os dias</option>
          {days.map((d) => <option key={d} value={d}>{fmtDay(d + "T12:00:00Z")}</option>)}
        </select>
        <span className="muted small">{shown.length} jogos</span>
      </div>
      <div className="table-wrap">
        <table className="goal-table">
          <thead>
            <tr><th>Jogo</th><th className="num">Golos esperados</th>{cols.map((c) => <th key={c} className="num">{c}</th>)}</tr>
          </thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.id}>
                <td className="teams">
                  <div className="small muted">{fmtDateTime(r.kickoff)} · {compLabel(r.comp)}</div>
                  <Link href={`/jogo/${r.id}/`}>{r.home} – {r.away}</Link>
                </td>
                <td className="num" data-label="Golos">{num(r.total, 1)}</td>
                {r.cells.map((c, i) => (
                  <td key={i} className="num" data-label={cols[i]}>
                    {c ? <><span className="cell-p">{pct(c.p, 0)}</span>{c.min != null && <span className="cell-min">≥ {odd(c.min)}</span>}</> : "—"}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
