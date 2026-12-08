import PickTable from "@/components/PickTable";
import { meta, pct, picks } from "@/lib/data";

export const metadata = { title: "Apostas de valor — Apostas IA" };

export default function Valor() {
  const e = meta.min_edge;
  const range = meta.odds_range ?? [1.4, 3.2];
  const ok = picks.value.filter((p) => p.verdict !== "veto");
  const vetoed = picks.value.filter((p) => p.verdict === "veto");
  return (
    <>
      <h1>Apostas de valor</h1>
      <p className="muted">
        A odd justa vem da Pinnacle (a casa mais precisa do mercado) sem a margem. Uma aposta entra nesta lista quando alguma casa paga
        pelo menos {pct(e["1x2"], 0)} acima da odd justa no 1X2 e na dupla hipótese, ou {pct(e.ou, 0)} nos golos e no handicap asiático.
        A <b>odd mínima</b> já inclui essa margem de segurança. Só entram odds entre {range[0].toFixed(2)} e {range[1].toFixed(2)}: no
        teste histórico, as odds altas só acrescentavam ruído. O analista lê as notícias de cada jogo e pode vetar uma aposta
        (passa o rato sobre o veredito para ver a razão).
      </p>
      <div className="notice">
        A Betano e a Bwin não estão disponíveis na fonte de odds: confirma tu a odd no site. A coluna Betclic/888 mostra as versões
        internacionais destas casas, que costumam andar perto das portuguesas mas não são iguais. As linhas a verde já pagam a odd mínima.
      </div>
      <PickTable picks={ok} mode="value" />
      {vetoed.length > 0 && (
        <>
          <h2>Vetadas pelo analista</h2>
          <p className="muted small">Tinham valor pelo preço, mas as notícias ou o contexto apontam contra. Ficam no histórico à parte, para medirmos se o veto ajuda.</p>
          <PickTable picks={vetoed} mode="value" limit={50} />
        </>
      )}
    </>
  );
}
