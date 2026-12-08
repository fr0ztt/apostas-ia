import PickTable from "@/components/PickTable";
import { meta, pct, picks } from "@/lib/data";

export const metadata = { title: "Apostas de valor — Apostas IA" };

export default function Valor() {
  const e = meta.min_edge;
  return (
    <>
      <h1>Apostas de valor</h1>
      <p className="muted">
        A odd justa vem da Pinnacle (a casa mais precisa do mercado) sem a margem. Uma aposta entra nesta lista quando alguma casa paga
        pelo menos {pct(e["1x2"], 0)} acima da odd justa no 1X2 e na dupla hipótese, ou {pct(e.ou, 0)} nos golos e no handicap asiático.
        A <b>odd mínima</b> já inclui essa margem de segurança.
      </p>
      <div className="notice">
        A Betano e a Bwin não estão disponíveis na fonte de odds: confirma tu a odd no site. A coluna Betclic/888 mostra as versões
        internacionais destas casas, que costumam andar perto das portuguesas mas não são iguais. As linhas a verde já pagam a odd mínima.
      </div>
      <PickTable picks={picks.value} mode="value" />
    </>
  );
}
