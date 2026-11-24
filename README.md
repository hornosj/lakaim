# Lakaim

Coach de mira pessoal. Você treina no navegador; o Lakaim mede o **mecanismo**
de cada movimento (reação, direção, overshoot, correções, atraso ao realinhar)
e um agente lê esses números e o seu histórico para dizer o que treinar.

Evolução direta do [aimscope](https://github.com/hornosj/aimscope): as medidas
cinemáticas (reamostragem, segmentação em bouts, SPARC, tremor) vêm do sensor
dele. O trainer no navegador, a análise contra o alvo real, a web e o agente
são novos, feitos para a Hacksgiving 2026 da Fly.io.

**Documentação:** [estado atual e linha do tempo](docs/estado-atual.md) ·
[decisões de arquitetura (ADRs)](docs/adr/README.md) ·
[gamificação](docs/design-gamificacao.md) ·
[gerador de cenários](docs/design-gerador.md) ·
[adaptativo](docs/design-adaptativo.md)

## Como funciona

```
navegador (aim trainer) ──▶ Fly Machine (site + repasse) ──Bearer──▶ Sprite do jogador
                                                                      ├─ análise por alvo
                                                                      ├─ disco: sessões, memória, chat
                                                                      └─ coach (laço de ferramentas)
                                                                           │ connector Anthropic
                                                                           ▼
                                                              api.sprites.dev/v1/gateway/anthropic/<id>
```

- **O Sprite é o computador do agente.** O serviço `lakaim` (porta 8080) analisa
  a sessão, guarda tudo no disco persistente (`/home/sprite/lakaim-data`) e o
  coach escreve a leitura em segundo plano. O Claude chega pelo **connector
  Anthropic** do gateway: o Sprite não guarda chave nenhuma, e a política do
  connector só libera sprites com o label `lakaim`.
- **O coach** (`lakaim.coach`) é um laço sobre a Messages API
  (`claude-opus-5-5`, thinking adaptive) com ferramentas que só leem números
  reais.
  - Sessões: `list_sessions`, `get_session`, `get_trials`, `compare_sessions`.
  - Partidas: `list_recordings`, `get_duels`.
  - Progresso: `get_progress`.
  - Uma ação: `generate_scenario`.
  - Memória durável: `read_memory`, `remember`.

  O modelo redige; a medição é do sensor.
- **O servidor** (`lakaim.server`) tem dois modos: motor (no Sprite) e repasse
  (`LAKAIM_UPSTREAM` + `LAKAIM_UPSTREAM_TOKEN`, na Machine).

### Sprite

```powershell
sprite create --skip-console --label lakaim lakaim-<jogador>
.\sprite\deploy.ps1 -Sprite lakaim-<jogador> -Connection <id do connector anthropic>
```

O `deploy.ps1` compila o front, empacota o que o git conhece e roda o
`sprite/setup.sh` lá dentro (troca o código, mantém o venv e os dados, recria o
serviço). `sprite/smoke.sh` e `sprite/chat_smoke.sh` testam de dentro.

### Jogadores (um coach por pessoa)

Cada pessoa entra com um **código pessoal** (`lakaim.players`), e tudo dela
(sessões, memória do coach, chat, gravações, cenários gerados) fica em
`<dados>/players/<id>/` no Sprite. O coach só enxerga a pasta de quem está
falando. O **dono** é quem paga os créditos do Claude: o Sprite recebe só o
sha256 do código dele (`LAKAIM_OWNER_CODE_SHA256`, calculado pelo
`deploy.ps1` a partir da variável de usuário `LAKAIM_ACCESS_CODE`), e o painel
**Jogadores** do site cria e revoga os códigos dos convidados. Os códigos são
guardados só como hash. Convidados têm um teto de idas ao coach por dia
(`LAKAIM_GUEST_LLM_PER_DAY`, 30). A Machine só repassa o código; quem decide é
o Sprite.

### Machine pública (https://lakaim.fly.dev)

O `Dockerfile` compila o front e roda o servidor em modo repasse. O `fly.toml`
aponta `LAKAIM_UPSTREAM` para o Sprite, e a máquina dorme sem tráfego. Um
secret só:

- `LAKAIM_UPSTREAM_TOKEN`: o token da org de Sprites, INTEIRO
  (`org/id/token-id/valor`). Mandar só a última parte dá 401.

A Machine não guarda código de acesso: ela repassa o `x-lakaim-code` de cada
pedido, e o Sprite decide quem é o jogador (ver "Jogadores" acima).

```powershell
fly deploy --app lakaim --remote-only --ha=false
```

No Windows, mande os secrets por arquivo (`cmd /c "fly secrets import < arquivo"`):
pelo pipe do PowerShell 5.1 o texto chega com BOM e o nome do primeiro secret
é recusado.

- `web/`: React + TypeScript.
  - O trainer é um canvas com Pointer Lock (`unadjustedMovement`, o count cru do mouse) lido por `pointerrawupdate`.
  - Câmera e alvos ficam numa sala 3D do tamanho da área dos alvos (`src/trainer/world.ts`, `room.ts`).
  - Tela cheia automática ao abrir um cenário.
  - Duas teclas por ação na aba Controles (`src/trainer/keys.ts`).
- `backend/`: Python. `lakaim.analyze` transforma a sessão (schema 1,
  `web/src/trainer/types.ts`) nas medidas; `lakaim.server` é o FastAPI.

## Rodar

```powershell
cd backend; python -m venv .venv; .\.venv\Scripts\python -m pip install -e ".[dev]"
cd ..\web; npm install; npm run build
cd ..\backend; .\.venv\Scripts\python -m uvicorn lakaim.server:app --port 8000
```

Abra http://localhost:8000 no Chrome ou no Edge (o Firefox não tem
`pointerrawupdate` e aplica a aceleração do sistema).

## Testes

```powershell
cd backend; .\.venv\Scripts\python -m pytest
cd web; npm run typecheck
```

Os testes geram sessões sintéticas com propriedades conhecidas (reação,
overshoot, correção lenta, atraso no tracking) e exigem que cada medida
recupere o que foi injetado. As sintéticas imitam a mão real da primeira
sessão: 0,028°/count, tremor de ±4 counts e a mão ainda em movimento quando o
alvo nasce. Depois de mudar uma medida, `python -m lakaim.reanalyze` refaz o
histórico guardado.

## Cenários

`web/src/trainer/catalog.ts` define 9 famílias próprias, uma por subcategoria
dos benchmarks da Voltaic (KovaaK's S5.5), cada uma com 3 níveis, mais o Flick
e o Tracking de diagnóstico. Os cenários são do Lakaim; o campo `voltaic` só
aponta o cenário do benchmark que treina a mesma habilidade.

| Categoria | Família | Subcategoria | Interação | Treina como |
|---|---|---|---|---|
| Clicking | Faísca | Dinâmico | clicar | Pasu, Popcorn, domiClick |
| Clicking | Grade | Estático | clicar | 1w4ts, ww5t |
| Clicking | Trilho | Linear | clicar | Frogtagon, Floating Heads |
| Tracking | Fio | Preciso | segurar | PGT, Snake Track |
| Tracking | Vespa | Reativo | segurar | Aether, Air Angelic, Ground |
| Tracking | Órbita | Controle | segurar | Raw Control, Controlsphere |
| Switching | Relâmpago | Velocidade | segurar até matar | DotTS, voxTS, EddieTS |
| Switching | Esquiva | Evasivo | segurar até matar | AvasiveTS, FlyTS |
| Switching | Ricochete | Estabilidade | segurar até matar | ControlTS, Penta Bounce |

Um motor paramétrico (`specScenario`) monta todas elas a partir da
especificação: 5 tipos de movimento (parado, strafe, linear, curvas suaves,
errático) e 3 interações. A especificação vai inteira na sessão, e a análise
(`lakaim.spec_analysis`) lê dali o raio e a interação.

Aparência (`appearance.ts`): 5 temas (Lakaim, Estático simples, Foco em
tracking, Alto contraste, Céu) e ajuste de fundo, alvo, cor com a mira em cima,
mira e anel de vida. Hitsounds (`sound.ts`): sintetizados com Web Audio, sem
arquivos.

O robô `web/scripts/bot.ts` (`npm run bot`) joga os 27 cenários com o motor
real e grava sessões reais: é a prova de ponta a ponta motor → sessão → análise.

**Adaptativo** (`docs/design-adaptativo.md`): a Faísca adaptativa ajusta a
velocidade do alvo, alvo a alvo, com uma escada que leva a ~70% de acerto; o
resultado é a velocidade de equilíbrio. O **harness** (`npm run harness`) põe 4
jogadores simulados para jogar com o motor real e semente fixa, e prova que
jogador melhor estabiliza mais rápido, sem sobreposição. A escada existe em
TypeScript e em Python, e um teste confere que as duas concordam teste a teste.

## Avaliação, trilha e liga (gamificação)

Inspirada no Duolingo, mas com o progresso MEDIDO (ver `docs/design-gamificacao.md`):

1. **Avaliação.** São 9 cenários de 40 s, um por habilidade. Ela termina no **Lakaim Score**, a média harmônica das energias de 100 a 1200 na escala da Voltaic, mostrado como número e estrela (radar).
2. **Trilha.** O coach sugere a ordem, da habilidade mais fraca para a mais forte, mas o jogador escolhe. Cada unidade tem lições e uma prova.
3. **Hábito.** XP, meta diária, ofensiva com um dia de folga por semana, fôlego do dia e missões.
4. **Liga dos amigos.** Ganha quem mais evoluiu na semana, não quem mira melhor.
5. **Mapas das partidas com estrelas.** A estrela mede quão perto do tamanho real da cabeça você chega.
6. **Régua.** É provisória: vem dos jogadores simulados do harness. Ligando a conta do KovaaK's, ela passa a se ancorar nos benchmarks da Voltaic S5.

## Gravador e cenários gerados das suas partidas

`recorder/` é o gravador Rust (evolução do gravador do aimscope): Raw Input a
1000 Hz e tela por DXGI no mesmo relógio QPC, mais a detecção dos inimigos do
Valorant pela cor do contorno, sem gravar vídeo. O `lakaim-recorder.exe` roda
no PC e ouve em `127.0.0.1:47800`; o site (aba **Gravador**) manda gravar,
parar e enviar. No Sprite, a partida vira duelos (`lakaim.recording`) e os
duelos viram um cenário (`lakaim.generator`), que aparece em **Gerados para
você**. O coach também gera pelo chat ("gera um cenário pro meu ponto fraco").
Desenho e decisões em `docs/design-gerador.md`.

```powershell
.\recorder\docker-test.ps1          # testes da detecção (Linux, no Docker)
.\recorder\docker-test.ps1 -Exe     # o .exe do Windows, em recorder\target-win\
```

## Medidas

| Cenário | Medida | O que é |
|---|---|---|
| Flick | Reação | spawn → início do movimento RUMO ao alvo (a componente da velocidade na direção dele, do pé da rampa). A mão ainda escorrega do abate anterior, então o movimento total não serve |
| Flick | Antecipação | movimento rumo ao alvo que começa antes de 100 ms: aposta, não reação. Fica fora da média da reação e vira uma taxa própria |
| Flick | Erro de direção | ângulo entre os primeiros 40 ms do movimento e a direção do alvo |
| Flick | Overshoot | quanto a mira passou do CENTRO do alvo, na linha spawn → alvo |
| Flick | Correções | submovimentos depois do primeiro, até o abate, que deslocam a mira ≥ 0,2° (deslocamento líquido: o vaivém do tremor não conta) |
| Flick | Eficiência | distância até o alvo / caminho percorrido |
| Tracking | Tempo na mira | fração do tempo com a mira dentro do alvo |
| Tracking | À frente / atrás | erro de yaw com sinal na direção do movimento do alvo |
| Tracking | Atraso ao realinhar | inversão do alvo → a mira vira junto (acima de 350 ms = perdido) |
