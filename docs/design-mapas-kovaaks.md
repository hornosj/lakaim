# Mapas do KovaaK's das playlists do dono

Status: **no código** desde 24/11/2026: 749 mapas classificados e consultáveis
pelo coach (`search_knowledge`, `kind="mapa"`). Desde 25/11 eles também **rodam
no site** (aba Mapas) e o coach cria **variações** deles
([ADR 0011](adr/0011-mapas-do-kovaaks-jogaveis-por-aproximacao.md)).

## De onde vêm

1. **As playlists inscritas do dono: 101, pela web.** O jogo mostrava 129; a
   diferença provavelmente é de playlists locais ou removidas do servidor.
   - O filtro `subscribed` da API do KovaaK's só responde com a sessão do
     jogador. O dono entrou no kovaaks.com no Chrome dele, e a lista foi lida da
     própria página (`/kovaaks/playlists`, chave "Subscribed").
   - O token não foi lido nem usado: a extensão bloqueia, e assim deve ser.
2. **Os cenários de cada playlist,** pela busca pública
   (`/webapp-backend/playlist/playlists?search=`), conferindo o id ou o número
   de inscritos.
   - 92 playlists vieram assim.
   - As outras 9 (nomes genéricos como "2024", ou com `?` corrompido) foram
     lidas clicando na playlist na tela.
3. **Os dados de cada mapa,** pela API pública:
   - `scenario/popular?scenarioNameSearch=` dá jogadas, descrição, autores e
     `leaderboardId`;
   - `scenario/details?leaderboardId=` dá tags, tipo de mira e data.
   - De 749 mapas únicos, 742 têm leaderboard, 741 têm descrição e 501 têm tags.

As fontes ficam em `backend/kvk_maps/fonte/`: `playlists.json`,
`scenarios.json` e `classificacao.json`, o cache do classificador.

## O esquema (`backend/lakaim/coach/kovaaks_maps.json`)

| Campo | Valores |
|---|---|
| `category` / `subcategory` | **Clicking**: Dynamic / Static / Linear Clicking; **Tracking**: Precise / Reactive / Control Tracking; **Switching**: Speed / Evasive / Stability Switching; **Movement**: Movement Aiming; **Other**: Other |
| `skills` | vocabulário fechado: flick, micro-ajuste, velocidade, precisão, reação, leitura de strafe, suavidade, reatividade, controle de braço, troca de alvo, estabilidade, vertical, headshot, crosshair placement, movimento do jogador, timing, percepção |
| `target` | `size` (tiny…large, mixed), `motion` (static, strafe, linear, smooth, erratic, bounce, 3d, mixed), `count` (1, 2-3, 4+) |
| `difficulty` | Novice, Intermediate, Advanced, Expert (estimada) |
| `valorant` | high, medium, low (quanto transfere) |
| `weaknesses` | ids dos cartões de fraqueza do coach (overshoot, correcoes, realinhar…) |
| `lakaim_family` | o cenário do Lakaim mais parecido (faisca = VT Pasu…), ou `null` |
| `summary`, `confidence` | uma frase em português e a confiança (alta, média ou baixa) |
| `playlists`, `plays`, `authors`, `leaderboardId`, `kovaaks_tags` | o que veio do KovaaK's |

As categorias são as do benchmark Voltaic S5, as mesmas que o catálogo do
Lakaim passou a usar ([ADR 0010](adr/0010-nomes-do-kovaaks-e-modelos.md)).
**Movement** e **Other** existem porque as playlists do dono têm mapas de mirar
se movendo e aquecimentos genéricos, que não cabem nas 9 categorias.

## Como foi classificado (`backend/kvk_maps/build.py`)

- **Modelo:** Sonnet 5.5 com saída estruturada (`output_config.format` com JSON
  schema e enums fechados).
- **Lotes:** 25 mapas por lote. Cada um leva o nome, a descrição, as tags, o
  tipo de mira e as playlists.
- **Cache:** fica no `classificacao.json`, então rodar de novo só classifica o
  que falta (`--force` refaz tudo).

```powershell
cd backend
.\.venv\Scripts\python.exe -m kvk_maps.build
```

**Limite:** a classificação é inferência do modelo a partir do nome, da
descrição e das tags, não dos parâmetros do cenário (o `.sce` não é público).
Por isso cada mapa traz a `confidence`, e os nomes opacos ("jane test",
"vib 3 1of1") saem com confiança baixa.

## Como o coach usa

- Cada mapa vira um cartão `kind="mapa"` no `search_knowledge`.
- **Fora da busca padrão**, para não afogar os 37 cartões curados. Os mapas
  entram com `kind="mapa"` ou com `weakness="<fraqueza>"`; este último devolve
  o cartão da fraqueza mais os mapas que a tratam.
- **Desempate:** entre mapas parecidos, ganha o que está em mais playlists do
  jogador e o mais jogado.
- **Regra do prompt:** além do cenário do Lakaim, indicar **um** mapa do
  KovaaK's para a mesma fraqueza, pelo nome exato, e nunca inventar nome.

## Como o jogador joga (aba Mapas)

- `GET /api/kovaaks/maps` entrega os mapas, e `web/src/trainer/kvkMaps.ts` converte cada um em `ScenarioSpec`:

| Da classificação | Vira |
|---|---|
| `category` | interação: Clicking → clicar, Tracking → segurar na mira, Switching → segurar até matar; Movement e Other ficam com a da família |
| `lakaim_family` (ou a subcategoria) | a família de base, no nível da `difficulty` (Expert = Advanced com +15% de velocidade e alvo 15% menor) |
| `target.size` | raio: tiny 0,6°, small 0,95°, medium 1,4°, large 2,2° no Advanced; Novice ×1,3, Intermediate ×1,12 |
| `target.motion` | o movimento da família que o tem: strafe do VT Pasu, linear do Frogtagon ou Penta Bounce, smooth do PGT ou Raw Control, erratic do Aether ou FlyTS; o 3D vira zigue-zague |
| `target.count` ou o nome | alvos ao mesmo tempo ("1w3ts" = 3); tracking sempre 1 |

- As regras de cada mapa ficam em `origin.rules` e aparecem em "Como foi convertido" e no resultado.
- "Abrir no KovaaK's" usa `steam://run/824270/?action=jump-to-scenario;name=<nome>`.
- Na leitura e no chat do coach, todo mapa citado pelo nome exato ganha o botão "▶ Jogar".
- A sessão leva `tier: "kovaaks"` e a família da base: conta nas missões, mas não na energia nem no Score.

## Variações do coach (`create_map_variant`)

- O coach guarda uma receita em `kvk_variants.jsonl`, na pasta do jogador: mapa de base, `radius_scale` e `speed_scale` (0,5–1,6), `targets` (1–6), `duration_s` (30–120) e `why`.
- O site monta a variação com a mesma conversão e lista em Mapas → Criados pelo coach (`GET /api/kovaaks/variants`).
- A mesma receita não se repete, e uma receita que não muda nada é recusada.

```powershell
cd web
npm run bot -- --kvk ../backend/lakaim/coach/kovaaks_maps.json ../sprite/.build/bot-kvk 3
```

Converte os 749 mapas, confere as faixas e joga 3 de cada subcategoria com o robô.

## Como atualizar

1. **Lista de inscritas:** entrar no kovaaks.com, abrir Playlists e ligar
   "Subscribed". A lista vem da página logada, como na primeira vez.
2. **Cenários e metadados:** grave a lista lida da página em `fonte/names.tsv` (índice, nome, inscritos) e rode
   `python -I kvk_maps/fetch_playlists.py kvk_maps/fonte` e depois
   `python -I kvk_maps/enrich.py kvk_maps/fonte`, que gera `fonte/scenarios.json`.
3. **Classificação:** `python -m kvk_maps.build`, que só classifica os mapas
   novos.
