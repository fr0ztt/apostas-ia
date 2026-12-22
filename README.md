# Apostas IA

Site (em português) só com **golos** (total de golos e ambas marcam): Liga Portugal, La Liga 1 e 2, Ligue 1 e 2, Premier League e Championship,
Bundesliga 1 e 2, Serie A e B, Liga dos Campeões, Liga Europa e Liga Conferência.

**Como funciona:**

1. Um modelo de **Poisson** estima os golos de cada equipa com os jogos dos últimos 3 anos.
2. O total de golos é ajustado ao preço da Pinnacle, sem margem. É esse preço que dá a probabilidade e a odd justa de cada linha.
3. A **odd mínima** é a odd justa + 2% (linha publicada pela Pinnacle), + 3% (linhas até meio golo dela) ou + 5% (restantes e ambas marcam).
4. Há **alerta** quando uma casa da API paga a odd mínima no total de golos, com odd entre 1,40 e 3,20. Há muitos dias sem nenhum.

Sem preço da Pinnacle o site mostra só as probabilidades: no backtest, apostar com o Poisson sozinho perdeu dinheiro.
Um **analista de IA grátis** (Gemini ou Groq) faz a leitura de cada jogo até 48 h antes do início e pode vetar alertas.
O backtest está na página **Como funciona** do site. O resultado dos alertas de golos foi positivo, mas não está provado que dê lucro.

## Estrutura

```
pipeline/            Python: dados, Poisson, odds, alertas, histórico, backtest
  run_daily.py       ponto de entrada (corre duas vezes por dia no GitHub Actions)
tests/               testes das regras dos golos
data/state/          estado guardado no repositório (histórico de apostas, mapa de nomes, odds)
web/                 site Next.js (export estático) servido pela Vercel
  data/*.json        gerado pelo pipeline; o site lê estes ficheiros no build
.github/workflows/   atualização diária automática
```

## Configuração (uma vez)

1. **GitHub, segredo da API de odds:** no repositório, *Settings → Secrets and variables → Actions → New repository secret*.
   Nome `ODDS_API_KEY`, valor a tua chave do The Odds API.
2. **Analista IA (grátis, recomendado):**
   - **Gemini:** entra em https://aistudio.google.com/apikey com uma conta Google, clica *Create API key* e guarda-a no GitHub
     como segredo `GEMINI_API_KEY`. Não precisa de cartão.
   - **Groq (opcional, alternativa se o Gemini falhar):** https://console.groq.com/keys, *Create API Key*, segredo `GROQ_API_KEY`.
   - Jogos com alerta usam o modelo forte (Gemini Flash, ~20 pedidos grátis/dia); os outros vão em grupos de 5 para o Flash-Lite
     (~500 pedidos/dia). Os limites grátis mudam: vê os teus em AI Studio → *Rate limits*. Para escolher outro modelo, cria as
     *variables* (não segredos) `GEMINI_MODEL` / `GEMINI_MODEL_LEVE` em Settings → Secrets and variables → Actions.
   - Sem chave ou com o limite esgotado, a leitura é escrita a partir das estatísticas (sem notícias nem veredito).
   - Nos planos grátis, o Google pode usar os pedidos para melhorar os produtos dele. Aqui só seguem estatísticas e títulos de notícias públicas.
3. **Vercel:** *Add New → Project →* importa este repositório.
   - **Root Directory:** `web`
   - Framework: Next.js (detetado automaticamente). Não é preciso mudar mais nada.
4. **Primeira execução:** no GitHub, *Actions → Atualização diária → Run workflow*, com "Recalcular o backtest" ligado.
   A primeira vez demora mais (descarrega todo o histórico). Depois corre sozinho às 05:17 e às 12:43 UTC (o GitHub pode atrasar
   estas execuções algumas horas).
5. **(Opcional) Deploy hook:** se a Vercel não fizer deploy depois dos commits automáticos do bot, cria um hook na Vercel
   (*Project → Settings → Git → Deploy Hooks*, branch `main`) e guarda o URL como segredo `VERCEL_DEPLOY_HOOK` no GitHub.

## Correr localmente

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
ODDS_API_KEY=... GEMINI_API_KEY=... .venv/bin/python -m pipeline.run_daily   # --no-odds para não gastar créditos
.venv/bin/python -m unittest discover tests
cd web && npm install && npm run dev                               # http://localhost:3000
```

## Limites e avisos

- **Odds:** plano gratuito do The Odds API (500 créditos/mês, 1 crédito por competição e execução). O pipeline gere o orçamento
  sozinho. A Betano, a Betclic, a Bwin e a 888sport não têm odds de golos na API: compara a odd mínima à mão na tua casa.
- **ClubElo:** usado nas taças europeias. Se estiver indisponível, o modelo usa só as forças das ligas.
- **Histórico:** cada alerta fica registado na primeira vez que aparece e é resolvido depois do jogo. As apostas
  antigas no resultado do jogo ficam à parte.
- Nenhum lucro é garantido. As casas recreativas limitam contas que ganham. Joga com responsabilidade (18+, casas licenciadas pelo SRIJ).
