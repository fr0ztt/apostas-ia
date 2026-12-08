import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
import { BankrollInput } from "@/components/Bankroll";
import { fmtDateTime, meta } from "@/lib/data";

export const metadata: Metadata = {
  title: "Apostas IA — apostas de valor no futebol",
  description: "Odds mínimas para apostar com valor nas principais ligas europeias, atualizadas todos os dias.",
  robots: { index: false, follow: false },
};

const NAV = [
  ["/", "Hoje"],
  ["/valor/", "Valor"],
  ["/provaveis/", "Prováveis"],
  ["/combinadas/", "Combinadas"],
  ["/jogos/", "Jogos"],
  ["/historico/", "Histórico"],
  ["/como-funciona/", "Como funciona"],
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-PT">
      <body>
        <header className="header">
          <div className="container header-inner">
            <Link href="/" className="brand">Apostas <span>IA</span></Link>
            <nav className="nav">
              {NAV.map(([href, label]) => <Link key={href} href={href}>{label}</Link>)}
            </nav>
            <BankrollInput />
          </div>
        </header>
        <main className="container">{children}</main>
        <footer className="footer container">
          <p>
            Atualizado: {fmtDateTime(meta.generated_at)} (hora de Lisboa)
            {meta.credits_remaining != null && <> · créditos de odds este mês: {meta.credits_remaining}</>}
          </p>
          <p className="small muted">
            Isto é informação estatística, não um conselho financeiro. Apostar envolve risco de perda; nenhum lucro é garantido.
            Joga só com dinheiro que podes perder e apenas em casas licenciadas pelo SRIJ. Proibido a menores de 18 anos.
            Se o jogo deixar de ser diversão, procura ajuda (SICAD: linha 1414).
          </p>
        </footer>
      </body>
    </html>
  );
}
