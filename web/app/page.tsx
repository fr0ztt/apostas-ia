import Link from "next/link";
import PickTable from "@/components/PickTable";
import { history, matches, meta, picks, signedPct } from "@/lib/data";

export default function Home() {
  const t = history.summary.total;
  const withPin = matches.filter((m) => m.has_pinnacle).length;
  return (
    <>
      <h1>Apostas de hoje e dos próximos dias</h1>
      <div className="notice info">
        <b>Como usar:</b> para cada aposta mostramos a <b>odd mínima</b>. Abre a tua casa ({meta.user_books.join(", ")}):
        se ela pagar <b>essa odd ou mais</b>, a aposta tem valor; se pagar menos, não apostes. A stake sugerida usa ¼ de Kelly
        sobre a banca que definires em cima.
      </div>
      <div className="grid">
        <div className="card stat"><div className="k">Jogos analisados</div><div className="v">{matches.length}</div><div className="small muted">{withPin} com preço de referência</div></div>
        <div className="card stat"><div className="k">Apostas de valor</div><div className="v">{picks.value.length}</div><div className="small muted">vantagem ≥ 2–3% sobre a odd justa</div></div>
        <div className="card stat"><div className="k">Mais prováveis</div><div className="v">{picks.safe.length}</div><div className="small muted">probabilidade ≥ 70%</div></div>
        <div className="card stat">
          <div className="k">Rendimento real</div>
          <div className={`v ${t.roi_min != null ? (t.roi_min >= 0 ? "pos" : "neg") : ""}`}>{t.n ? signedPct(t.roi_min) : "—"}</div>
          <div className="small muted">{t.n ? `${t.n} apostas resolvidas` : `${history.summary.pending} à espera de resultado`}</div>
        </div>
      </div>
      <div className="row space"><h2>Melhores apostas de valor</h2><Link href="/valor/">Ver todas →</Link></div>
      <PickTable picks={picks.value} mode="value" limit={10} />
      <div className="row space"><h2>Mais prováveis</h2><Link href="/provaveis/">Ver todas →</Link></div>
      <PickTable picks={picks.safe} mode="safe" limit={5} />
    </>
  );
}
