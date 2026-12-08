"use client";
// Tabela de apostas ("Valor" ou "Mais prováveis") com filtros.
import Link from "next/link";
import { useMemo, useState } from "react";
import { Stake } from "./Bankroll";
import { MARKET_NAMES, VERDICT_BADGE, VERDICT_LABEL, compLabel, dayKey, fmtDateTime, fmtDay, odd, pct, signedPct } from "@/lib/format";
import type { Pick } from "@/lib/data";

export default function PickTable({ picks, mode, limit }: { picks: Pick[]; mode: "value" | "safe"; limit?: number }) {
  const [comp, setComp] = useState("");
  const [market, setMarket] = useState("");
  const [day, setDay] = useState("");
  const [onlyRef, setOnlyRef] = useState(false);

  const comps = useMemo(() => Array.from(new Set(picks.map((p) => p.comp))), [picks]);
  const markets = useMemo(() => Array.from(new Set(picks.map((p) => p.market))), [picks]);
  const days = useMemo(() => Array.from(new Set(picks.map((p) => dayKey(p.kickoff)))).sort(), [picks]);

  let rows = picks.filter(
    (p) => (!comp || p.comp === comp) && (!market || p.market === market) && (!day || dayKey(p.kickoff) === day) && (!onlyRef || p.value_ref),
  );
  if (limit) rows = rows.slice(0, limit);

  return (
    <div>
      {!limit && (
        <div className="filters">
          <select value={comp} onChange={(e) => setComp(e.target.value)}>
            <option value="">Todas as competições</option>
            {comps.map((c) => <option key={c} value={c}>{compLabel(c)}</option>)}
          </select>
          <select value={market} onChange={(e) => setMarket(e.target.value)}>
            <option value="">Todos os mercados</option>
            {markets.map((m) => <option key={m} value={m}>{MARKET_NAMES[m] ?? m}</option>)}
          </select>
          <select value={day} onChange={(e) => setDay(e.target.value)}>
            <option value="">Todos os dias</option>
            {days.map((d) => <option key={d} value={d}>{fmtDay(d + "T12:00:00Z")}</option>)}
          </select>
          {mode === "value" && (
            <label className="chk">
              <input type="checkbox" checked={onlyRef} onChange={(e) => setOnlyRef(e.target.checked)} />
              Só com Betclic/888 já ≥ odd mínima
            </label>
          )}
          <span className="muted small">{rows.length} apostas</span>
        </div>
      )}
      {rows.length === 0 ? (
        <div className="card muted">Sem apostas para mostrar neste momento.</div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Jogo</th>
                <th>Aposta</th>
                <th className="num" title="Probabilidade justa (Pinnacle sem margem)">Prob.</th>
                <th className="num" title="Odd justa = 1 / probabilidade">Odd justa</th>
                <th className="num" title="Aposta só se a tua casa pagar pelo menos isto">Odd mínima</th>
                <th className="num" title="Betclic (França) ou 888sport, versões internacionais">Betclic/888</th>
                <th className="num">Melhor casa</th>
                {mode === "value" && <th className="num" title="Melhor odd vs odd justa">Vantagem</th>}
                <th className="num" title="¼ Kelly à odd mínima, máx. 3% da banca">Stake</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id + p.key} className={p.verdict === "veto" ? "vetoed" : mode === "value" && p.value_ref ? "value" : ""}>
                  <td className="teams">
                    <div className="small muted">{fmtDateTime(p.kickoff)} · {compLabel(p.comp)}</div>
                    <Link href={`/jogo/${p.id}/`}>{p.home} – {p.away}</Link>
                  </td>
                  <td>
                    {p.label}{" "}
                    {mode === "value" && p.verdict && (
                      <span className={`badge ${VERDICT_BADGE[p.verdict]}`} title={p.verdict_reason ?? ""}>{VERDICT_LABEL[p.verdict]}</span>
                    )}
                    <div className="small muted">{MARKET_NAMES[p.market] ?? p.market}</div>
                    {p.verdict === "veto" && p.verdict_reason && <div className="small neg">{p.verdict_reason}</div>}
                  </td>
                  <td className="num">{pct(p.p)}</td>
                  <td className="num">{odd(p.fair)}</td>
                  <td className="num"><span className="min-odd">{odd(p.min_odd)}</span></td>
                  <td className="num">
                    {p.ref ? (
                      <span className={p.ref.odd >= (p.min_odd ?? 99) ? "pos" : ""}>
                        {odd(p.ref.odd)} <span className="muted small">{p.ref.book.replace(" (FR)", "")}</span>
                      </span>
                    ) : "—"}
                  </td>
                  <td className="num">
                    {p.best ? (<>{odd(p.best.odd)} <span className="muted small">{p.best.book}</span></>) : "—"}
                  </td>
                  {mode === "value" && <td className="num pos">{signedPct(p.edge)}</td>}
                  <td className="num"><Stake fraction={p.kelly_min} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
