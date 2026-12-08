import PickTable from "@/components/PickTable";
import { picks } from "@/lib/data";

export const metadata = { title: "Apostas mais prováveis — Apostas IA" };

export default function Provaveis() {
  return (
    <>
      <h1>Apostas mais prováveis</h1>
      <p className="muted">
        A seleção mais provável de cada jogo (probabilidade de pelo menos 70%). Acertam muitas vezes, mas pagam pouco: só compensam
        se a tua casa pagar a <b>odd mínima</b> ou mais. Abaixo disso, a longo prazo perdem dinheiro.
      </p>
      <PickTable picks={picks.safe} mode="safe" />
    </>
  );
}
