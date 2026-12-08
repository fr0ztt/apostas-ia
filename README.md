# Apostas IA

Site (em português) com apostas de valor no futebol: Liga Portugal, La Liga 1 e 2, Ligue 1 e 2, Premier League e Championship,
Bundesliga 1 e 2, Serie A e B, Liga dos Campeões, Liga Europa e Liga Conferência.

**Como funciona:** as odds da Pinnacle, sem margem, dão a probabilidade justa de cada resultado. Para cada aposta o site mostra a
**odd mínima** (odd justa + 2–3%). Se a tua casa pagar essa odd ou mais, a aposta tem valor. Um modelo estatístico próprio
(Dixon-Coles + Elo + LightGBM + ClubElo nas taças) dá golos e cantos esperados e os mercados sem odd de referência.
Os detalhes e o backtest estão na página **Como funciona** do site.

## Estrutura

```
pipeline/            Python: dados, modelos, odds, apostas, histórico, backtest
  run_daily.py       ponto de entrada (corre todos os dias no GitHub Actions)
data/state/          estado guardado no repositório (histórico de apostas, mapa de nomes, odds)
web/                 site Next.js (export estático) servido pela Vercel
  data/*.json        gerado pelo pipeline; o site lê estes ficheiros no build
.github/workflows/   atualização diária automática
```

## Configuração (uma vez)

1. **GitHub, segredo da API de odds:** no repositório, *Settings → Secrets and variables → Actions → New repository secret*.
   Nome `ODDS_API_KEY`, valor a tua chave do The Odds API.
2. **Vercel:** *Add New → Project →* importa este repositório.
   - **Root Directory:** `web`
   - Framework: Next.js (detetado automaticamente). Não é preciso mudar mais nada.
3. **Primeira execução:** no GitHub, *Actions → Atualização diária → Run workflow*, com "Recalcular o backtest" ligado.
   A primeira vez demora mais (descarrega todo o histórico). Depois corre sozinho todos os dias às 07:23 UTC.
4. **(Opcional) Deploy hook:** se a Vercel não fizer deploy depois dos commits automáticos do bot, cria um hook na Vercel
   (*Project → Settings → Git → Deploy Hooks*, branch `main`) e guarda o URL como segredo `VERCEL_DEPLOY_HOOK` no GitHub.

## Correr localmente

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
ODDS_API_KEY=a_tua_chave .venv/bin/python -m pipeline.run_daily   # --no-odds para não gastar créditos
cd web && npm install && npm run dev                               # http://localhost:3000
```

## Limites e avisos

- **Odds:** plano gratuito do The Odds API (500 créditos/mês). O pipeline gere o orçamento sozinho e só pede odds para
  competições com jogos nas 48 h seguintes. A Betano e a Bwin não estão na API. A Betclic e a 888sport aparecem nas versões
  internacionais, por isso confirma sempre a odd na tua casa.
- **ClubElo:** usado nas taças europeias. Se estiver indisponível, o modelo usa só as forças das ligas.
- **Histórico:** cada aposta de valor fica registada na primeira vez que aparece e é resolvida depois do jogo.
- Nenhum lucro é garantido. As casas recreativas limitam contas que ganham. Joga com responsabilidade (18+, casas licenciadas pelo SRIJ).
