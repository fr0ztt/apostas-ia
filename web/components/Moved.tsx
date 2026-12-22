// Páginas da versão anterior (valor, prováveis, combinadas): encaminham para os alertas de golos.
import Link from "next/link";

export default function Moved() {
  return (
    <>
      <meta httpEquiv="refresh" content="0; url=/" />
      <h1>Esta página mudou</h1>
      <p>O site agora trata só de golos. <Link href="/">Ver os alertas e as odds mínimas</Link></p>
    </>
  );
}
