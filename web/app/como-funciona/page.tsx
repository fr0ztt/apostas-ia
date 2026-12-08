import EquityCurve from "@/components/EquityCurve";
import { MARKET_NAMES, backtest, meta, odd, pct, signedPct } from "@/lib/data";

export const metadata = { title: "Como funciona — Apostas IA" };

export default function ComoFunciona() {
  const v = backtest.value;
  const strategies = Object.entries(v.strategies);
  const seasons = Object.keys(v.combined.by_season ?? {}).sort();
  const acc = Object.entries(backtest.accuracy).sort(([a], [b]) => a.localeCompare(b));
  return (
    <>
      <h1>Como funciona</h1>

      <h2>1. A ideia em poucas palavras</h2>
      <p>
        Prever futebol melhor do que o mercado é muito difícil. Testámos um modelo estatístico próprio (ataque/defesa de cada equipa,
        Elo e um modelo de aprendizagem automática) em mais de 40 mil jogos, e ele é bom, mas não bate as odds de fecho das casas mais
        precisas. Apostar só com base nele perdia cerca de 4% por aposta.
      </p>
      <p>
        O que funciona é outra coisa: a <b>Pinnacle</b> é a casa com as odds mais precisas (aceita apostadores profissionais e tem margens
        baixas). Tiramos a margem às odds dela e obtemos a <b>probabilidade justa</b> de cada resultado. Quando outra casa paga mais do
        que essa odd justa (mais uma margem de segurança), a aposta tem valor esperado positivo. É isso que este site procura.
      </p>

      <h2>2. A odd mínima</h2>
      <p>
        Para cada aposta mostramos a <b>odd mínima</b> = odd justa × (1 + margem). A margem é {pct(meta.min_edge["1x2"], 0)} no resultado
        e dupla hipótese, e {pct(meta.min_edge.ou, 0)} nos golos e no handicap asiático. Abre a tua casa: se pagar a odd mínima ou mais,
        aposta; se pagar menos, não. Não apostamos nunca na Pinnacle: ela serve só de referência de preço.
      </p>
      <p>
        A stake sugerida é ¼ do critério de Kelly à odd mínima, com um máximo de {pct(meta.kelly_cap, 0)} da banca por aposta. Define a tua
        banca no topo da página; fica guardada só no teu navegador.
      </p>

      <h2>3. Teste histórico (2018–2026)</h2>
      <p className="muted">
        Simulação com odds reais de sexta-feira antes de cada jogo (dados football-data.co.uk), 1 unidade por aposta, nas 11 ligas.
        &quot;Melhor odd&quot; é a melhor odd entre todas as casas listadas; &quot;Bet365&quot; representa uma casa comum.
        O CLV mede quanto a odd apostada bateu a odd de fecho da Pinnacle: é o melhor indicador de vantagem real a longo prazo.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>Mercado</th><th>Casa</th><th className="num">Margem</th><th className="num">Apostas</th><th className="num">Odd média</th>
              <th className="num">Rendimento</th><th className="num" title="Erro padrão: o rendimento real está, com ~95% de confiança, a ±2 erros padrão">± erro</th><th className="num">CLV</th></tr>
          </thead>
          <tbody>
            {strategies.map(([k, s]) => (
              <tr key={k}>
                <td>{MARKET_NAMES[s.market] ?? s.market}</td>
                <td>{s.book}</td>
                <td className="num">{pct(s.edge, 0)}</td>
                <td className="num">{s.n}</td>
                <td className="num">{odd(s.avg_odd)}</td>
                <td className={`num ${(s.roi ?? 0) >= 0 ? "pos" : "neg"}`}>{signedPct(s.roi)}</td>
                <td className="num muted">{pct(s.se)}</td>
                <td className={`num ${(s.clv ?? 0) >= 0 ? "pos" : "neg"}`}>{signedPct(s.clv)}</td>
              </tr>
            ))}
            <tr>
              <td><b>Tudo junto</b></td><td></td><td></td>
              <td className="num"><b>{v.combined.n}</b></td>
              <td className="num">{odd(v.combined.avg_odd)}</td>
              <td className={`num ${(v.combined.roi ?? 0) >= 0 ? "pos" : "neg"}`}><b>{signedPct(v.combined.roi)}</b></td>
              <td className="num muted">{pct(v.combined.se)}</td>
              <td className="num pos">{signedPct(v.combined.clv)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div className="card"><h3>Lucro acumulado no teste (unidades)</h3><EquityCurve points={v.curve} /></div>
      {seasons.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Época</th>{seasons.map((s) => <th key={s} className="num">{s}/{(+s + 1) % 100}</th>)}</tr></thead>
            <tbody><tr><td>Rendimento</td>{seasons.map((s) => {
              const r = v.combined.by_season![s];
              return <td key={s} className={`num ${r >= 0 ? "pos" : "neg"}`}>{signedPct(r)}</td>;
            })}</tr></tbody>
          </table>
        </div>
      )}

      <h2>4. O que isto quer (e não quer) dizer</h2>
      <ul>
        <li>As apostas tiveram <b>CLV positivo em todos os mercados</b>: bateram a odd de fecho da Pinnacle. É o sinal mais fiável de vantagem real.</li>
        <li>No rendimento, os golos e o handicap asiático à melhor odd foram positivos; o 1X2 ficou perto de zero. O total combinado é positivo
          mas pequeno e dentro da margem de erro: <b>não há garantia de lucro</b>, e há épocas negativas.</li>
        <li>A &quot;melhor odd&quot; histórica inclui casas que não existem em Portugal. Na prática vais ter menos apostas, porque só contam as
          que a tua casa paga acima da odd mínima.</li>
        <li>As casas recreativas limitam as contas que ganham com regularidade. Se isso acontecer, é sinal de que estás a apostar bem.</li>
        <li>Mercados marcados como <span className="badge blue">modelo</span> (ambas marcam, intervalo, cantos, outras linhas de golos) não têm odd
          da Pinnacle: são estimativas do nosso modelo, <b>não validadas</b> no teste. Usa-as só como informação.</li>
        <li>As odds mudam ao longo do dia. Confirma sempre a odd no momento de apostar.</li>
      </ul>

      <h2>5. O modelo estatístico (a &quot;força&quot; de cada equipa)</h2>
      <p>
        Cada equipa tem uma força de ataque e de defesa, estimada com os resultados dos últimos 3 anos (os jogos recentes pesam mais), ajustada
        à liga e ao fator casa, e um rating Elo. Nas taças europeias combinamos estes valores com o ClubElo. Um modelo de aprendizagem
        automática junta isto com remates, cantos, forma e descanso. O modelo dá os golos e cantos esperados e as probabilidades dos mercados
        sem odd de referência.
      </p>
      {acc.length > 0 && (
        <>
          <p className="muted">Precisão no resultado 1X2 (log-loss, menor é melhor): o modelo fica perto do mercado mas não o bate, por isso não o usamos para escolher apostas onde há odd da Pinnacle.</p>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Ano</th><th className="num">Jogos</th><th className="num">Modelo</th><th className="num">Mercado</th></tr></thead>
              <tbody>
                {acc.map(([y, a]) => (
                  <tr key={y}><td>{y}</td><td className="num">{a.n}</td><td className="num">{a.model.toFixed(4)}</td><td className="num">{a.market.toFixed(4)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <h2>6. Dados</h2>
      <p className="small muted">
        Resultados e estatísticas: football-data.co.uk. Odds: The Odds API (região europeia; a Betano e a Bwin não estão disponíveis, Betclic
        e 888sport aparecem nas versões internacionais). Taças europeias: openfootball e ClubElo. Atualizado automaticamente todos os dias.
      </p>
    </>
  );
}
