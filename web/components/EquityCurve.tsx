// Curva de lucro acumulado (unidades) em SVG simples, gerada no servidor.
export default function EquityCurve({ points, height = 220 }: { points: { t: string; u: number }[]; height?: number }) {
  if (points.length < 2) return <div className="card muted">Ainda não há apostas resolvidas suficientes para desenhar a curva.</div>;
  const W = 800, H = height, P = 36;
  const us = points.map((p) => p.u);
  const lo = Math.min(0, ...us), hi = Math.max(0, ...us);
  const span = hi - lo || 1;
  const x = (i: number) => P + (i / (points.length - 1)) * (W - 2 * P);
  const y = (u: number) => H - P - ((u - lo) / span) * (H - 2 * P);
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.u).toFixed(1)}`).join("");
  const last = points[points.length - 1];
  const color = last.u >= 0 ? "#22c55e" : "#ef4444";
  const year = (t: string) => t.slice(0, 4);
  const ticks: number[] = [];
  points.forEach((p, i) => { if (i === 0 || year(p.t) !== year(points[i - 1].t)) ticks.push(i); });
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="curve" role="img" aria-label={`Lucro acumulado: ${last.u.toFixed(1)} unidades`}>
      <line x1={P} x2={W - P} y1={y(0)} y2={y(0)} stroke="#475569" strokeDasharray="4 4" />
      {ticks.map((i) => (
        <g key={i}>
          <line x1={x(i)} x2={x(i)} y1={P / 2} y2={H - P} stroke="#1e293b" />
          <text x={x(i) + 3} y={H - P + 16} fill="#94a3b8" fontSize="12">{ticks.length > 1 ? year(points[i].t) : points[i].t.slice(0, 10)}</text>
        </g>
      ))}
      <text x={4} y={y(hi) + 4} fill="#94a3b8" fontSize="12">{hi.toFixed(0)}</text>
      <text x={4} y={y(lo) + 4} fill="#94a3b8" fontSize="12">{lo.toFixed(0)}</text>
      <path d={d} fill="none" stroke={color} strokeWidth="2" />
      <text x={W - P} y={y(last.u) > H / 2 ? H - P + 18 : y(last.u) - 10} fill="#e2e8f0" fontSize="13" textAnchor="end">{last.u >= 0 ? "+" : "−"}{Math.abs(last.u).toFixed(1).replace(".", ",")} u</text>
    </svg>
  );
}
