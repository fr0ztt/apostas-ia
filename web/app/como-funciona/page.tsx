import EquityCurve from "@/components/EquityCurve";
import { backtest, meta, odd, pct, signedPct } from "@/lib/data";
import type { StratAgg } from "@/lib/data";

export const metadata = { title: "Como funciona — Apostas IA" };

const season = (s: string | number) => `${s}/${String((+s + 1) % 100).padStart(2, "0")}`;

function Row({ name, book, s }: { name: string; book: string; s: StratAgg }) {
  return (
    <tr>
      <td>{name}</td><td>{book}</td>
      <td className="num">{s.n}</td><td className="num">{odd(s.avg_odd)}</td>
      <td className={`num ${(s.roi ?? 0) >= 0 ? "pos" : "neg"}`}>{signedPct(s.roi)}</td>
      <td className="num muted">± {pct(s.se == null ? null : 1.96 * s.se)}</td>
    </tr>
  );
}

export default function ComoFunciona() {
  const bt = backtest;
  const best = bt.value["Melhor odd"], b365 = bt.value["Bet365"];
  const seasons = Object.entries(best.by_season ?? {}).sort(([a], [b]) => a.localeCompare(b));
  const e = meta.edges;
  return (
    <div className="prose">
      <h1>Como funciona</h1>
      <p>O site só trata de golos: total de golos e ambas marcam. Há três passos.</p>
      <ol>
        <li><b>Poisson.</b> Com os jogos dos últimos 3 anos, calculamos quantos golos cada equipa deve marcar e a probabilidade de cada resultado.</li>
        <li><b>Preço de referência.</b> Ajustamos o total de golos ao preço da Pinnacle, a casa com as odds mais certeiras, depois de lhe tirar a margem. No teste, isto acertou mais do que o Poisson sozinho em todos os mercados.</li>
        <li><b>Odd mínima.</b> É a odd justa mais uma margem de segurança: {pct(e.line, 0)} na linha que a Pinnacle publica, {pct(e.near, 0)} nas linhas vizinhas e {pct(e.far, 0)} nas restantes e em ambas marcam.</li>
      </ol>

      <h2>Quando há alerta</h2>
      <p>
        Há alerta quando uma das casas que acompanhamos paga a odd mínima ou mais no total de golos, com odd entre {odd(meta.odds_range[0])} e {odd(meta.odds_range[1])}.
        Contam só a linha da Pinnacle e as que ficam até meio golo dela. É raro: há muitos dias sem nenhum.
      </p>
      <p>
        A Betano, a Betclic, a Bwin e a 888sport não têm odds de golos na nossa fonte. Por isso mostramos a odd mínima de todos os jogos: abres a tua casa e comparas.
      </p>

      <h2>As probabilidades acertam?</h2>
      <p>
        Sim. Esta tabela junta {bt.calibration["Mais de 2,5"].n} jogos desde {season(bt.seasons[0])}, sempre com previsões feitas antes do jogo. Se dizemos 75%, deve acontecer cerca de 75% das vezes.
      </p>
      <div className="grid mid">
        {Object.entries(bt.calibration).map(([name, c]) => (
          <div key={name} className="card">
            <h3 style={{ marginTop: 0 }}>{name}</h3>
            <table>
              <thead><tr><th className="num">Dissemos</th><th className="num">Aconteceu</th><th className="num">Jogos</th></tr></thead>
              <tbody>{c.bins.map((b) => <tr key={b.p}><td className="num">{pct(b.p, 0)}</td><td className="num">{pct(b.real, 0)}</td><td className="num muted">{b.n}</td></tr>)}</tbody>
            </table>
          </div>
        ))}
      </div>

      <h2>Dá lucro?</h2>
      <p>
        <b>Não está provado que dê nas tuas casas.</b> O teste usa mais/menos 2,5 golos, a única linha com odds históricas, em 11 ligas desde {season(bt.seasons[0])}. A margem de erro é de 95%.
      </p>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Método</th><th>Odds usadas</th><th className="num">Apostas</th><th className="num">Odd média</th><th className="num">Rendimento</th><th className="num">Margem de erro</th></tr></thead>
          <tbody>
            <Row name="Só Poisson" book="Bet365" s={bt.poisson_bets["Bet365"]} />
            <Row name="Só Poisson" book="Melhor odd do mercado" s={bt.poisson_bets["Melhor odd"]} />
            <Row name="Regra dos alertas" book="Bet365" s={b365} />
            <Row name="Regra dos alertas" book="Melhor odd do mercado" s={best} />
          </tbody>
        </table>
      </div>
      <ul>
        <li><b>Apostar só com o Poisson perde dinheiro.</b> Quando ele discorda das casas, normalmente são elas que têm razão. Por isso não há odd mínima sem preço da Pinnacle.</li>
        <li><b>A regra dos alertas só foi positiva com a melhor odd entre dezenas de casas</b>, muitas delas fora de Portugal. Numa casa só, como a Bet365, houve {b365.n} apostas em todo o teste, o que não chega para concluir nada.</li>
        <li><b>Noutras 9 ligas, o ganho foi mais pequeno:</b> +2,1%, com margem de erro de ± 4,9%. Pode ser só sorte.</li>
        <li>As linhas convertidas a partir do preço da Pinnacle não têm odds históricas para testar o lucro. Só confirmámos que o preço convertido bate certo com o das casas.</li>
        <li>As casas costumam limitar as contas de quem ganha com regularidade.</li>
      </ul>
      <div className="card"><h3 style={{ marginTop: 0 }}>Regra dos alertas à melhor odd: lucro acumulado (unidades)</h3><EquityCurve points={bt.curve} /></div>
      {seasons.length > 0 && (
        <div className="table-wrap" style={{ marginTop: 12 }}>
          <table>
            <thead><tr><th>Época</th>{seasons.map(([s]) => <th key={s} className="num">{season(s)}</th>)}</tr></thead>
            <tbody>
              <tr><td>Rendimento</td>{seasons.map(([s, x]) => <td key={s} className={`num ${x.roi >= 0 ? "pos" : "neg"}`}>{signedPct(x.roi)}</td>)}</tr>
              <tr><td>Apostas</td>{seasons.map(([s, x]) => <td key={s} className="num muted">{x.n}</td>)}</tr>
            </tbody>
          </table>
        </div>
      )}

      <h2>A leitura de cada jogo</h2>
      <p>
        Até 48 h antes do início, um analista de IA gratuito lê as estatísticas e as notícias das duas equipas e explica que jogo espera em golos.
        Nos jogos com alerta pode confirmar, ficar neutro ou vetar, mas nunca cria apostas. Não está provado que o veto ajude, por isso os vetados ficam registados à parte.
        Quando o limite grátis acaba, a leitura é escrita só com as estatísticas e fica marcada como tal. A IA pode enganar-se: confirma nas fontes.
      </p>

      <h2>Stake e dados</h2>
      <p>
        A stake sugerida é um quarto do critério de Kelly, no máximo {pct(meta.kelly_cap, 0)} da banca. A banca que escreves no topo fica só no teu navegador.
      </p>
      <p className="small muted">
        Resultados: football-data.co.uk. Odds de golos: The Odds API. Taças europeias: openfootball e ClubElo. Notícias: Google News e Bing News. Análise: Gemini e Groq.
      </p>
    </div>
  );
}
