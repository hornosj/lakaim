# Estado atual do Lakaim

Atualizado em 25/11/2026 (mapas do KovaaK's jogáveis; antes, commit `bbeb2e4`). Projeto da
Hacksgiving 2026 da Fly.io: agente num Sprite com o connector Anthropic,
construído de 23 a 29/11, com prazo à meia-noite PST de 29/11.

As decisões e os porquês estão nos [ADRs](adr/README.md). Este arquivo diz **o
que existe, o que foi provado e o que falta**.

## No ar

| Peça | Onde | Estado |
|---|---|---|
| Site público | https://lakaim.fly.dev (Fly app `lakaim`, `gru`, dorme sem tráfego) | no ar, modo repasse |
| Agente e dados | Sprite `lakaim-joao` (label `lakaim`), serviço `lakaim` na porta 8080 | no ar, modo motor, coach pelo gateway |
| Claude | connector Anthropic da org de Sprites, política `sprite_labels: [lakaim]` | `claude-opus-5-5`, thinking adaptive, esforço medium |
| Código | repositório privado `hornosj/lakaim`, branch `main` | 9 commits, contando o desta documentação |
| Jogadores | o dono e 6 códigos de convidado | ninguém além do dono jogou ainda |

Segredos: só existem nas variáveis de usuário do PC do dono (`CLAUDE_API_KEY`,
`SPRITE_API_KEY`, `LAKAIM_ACCESS_CODE`) e no secret `LAKAIM_UPSTREAM_TOKEN` da
Machine. O Sprite recebe apenas o sha256 do código do dono.

## O que funciona e como foi provado

| Área | O que faz | Prova |
|---|---|---|
| Trainer no navegador | Pointer Lock cru, 9 famílias × 3 níveis, Flick e Tracking de diagnóstico, 5 temas, hitsounds | sessão real do dono (81 abates, 1000 Hz, relógio alinhado: 81 de 81 cliques dentro do alvo); robô (`npm run bot`) jogou os 27 cenários |
| Análise contra o alvo | reação, antecipação, direção, overshoot, correções, tracking e switching | 116 testes com sessões sintéticas de propriedade conhecida |
| Coach | leitura de cada sessão, chat e memória durável, 10 ferramentas | ponta a ponta no Sprite (~10 s e ~US$ 0,05 por leitura); escolheu o foco do gerador pelos números |
| Playbook do coach | como falar: um foco, dica no efeito e não no músculo, ponte de vocabulário, dicas de mão por fraqueza ([design](design-playbook.md), [ADR 0009](adr/0009-linguagem-destilada-no-prompt-conhecimento-por-ferramenta.md)) | leitura real antes e depois na sessão do dono, rodada no PC; publicado no Sprite em 24/11 |
| Conhecimento do coach | 37 cartões curados (cenários, fraquezas, métodos) com fonte e data, ferramenta `search_knowledge` (BM25 em memória) e papéis no prompt: o dado diagnostica, o cartão dá o método ([design](design-conhecimento.md)) | 14 perguntas fixas com o cartão certo em 1º; leitura real antes e depois (trocou a Grade pela Faísca ao ver o jogador em Celeste); publicado no Sprite em 24/11 (chat de fumaça pelo gateway usou search_knowledge) |
| Evals do coach | 10 casos com fraqueza plantada (`backend/evals/`), verificações automáticas (mapa, cartão, número sem origem) e juiz com rubrica; compara com e sem cartões | rodada 2: mapa certo 100% com cartões contra 89% sem, nota do mapa 4,33 contra 3,94, zero número inventado, zero resposta vazia ([design](design-evals.md)) |
| Adaptativo | Faísca com escada 2-para-1; o resultado é o equilíbrio | harness: escadas TS e Python idênticas teste a teste |
| Gravador e gerador | `lakaim-recorder.exe` comandado pelo site, duelos e cenário gerado com raio adaptativo. Desde 25/11 (0.3.0): reabre a captura de tela depois do `ACCESS_LOST`, segue o monitor do jogo, faz o censo de cor e avisa ao vivo; o site explica por que deu 0 duelos e serve o `.exe` em `/download/` ([design](design-gerador.md)) | gravador real nesta máquina e gravação sintética pelo caminho público inteiro; partida real de 25/11 diagnosticada (a tela parou aos 4,7 s de 303 s, Valorant em tela cheia exclusiva); 0.3.0 provado na área de trabalho com quedas simuladas. Ainda não publicado |
| Jogadores | código pessoal, pastas separadas, painel do dono, teto de 30 leituras por dia para convidados | dois jogadores no site público: isolamento total, 401 depois de revogar |
| Gamificação | avaliação, Score e estrela, trilha, XP, ofensiva, missões, conquistas, liga por evolução, estrelas dos mapas gerados, âncora do KovaaK's | testes de `game.py` e das rotas; telas conferidas no navegador com dados do harness |
| Sala e controles | sala 3D do tamanho da área dos alvos, tela cheia ao abrir o cenário, 2 teclas por ação | sala conferida na prévia e na arena; captura das teclas conferida |
| Pacote do KovaaK's | aba KovaaK's: 138 temas, 73 miras e 480 sons do "KVK Settings 2025" em `/kvk`, mais o botão que aplica as settings do autor ([design](design-kovaaks.md)) | 480 sons decodificam e 73 miras carregam no navegador; sessão renderiza o tema e a mira em imagem; publicado em 24/11 (Sprite e Machine; /kvk responde 200 em lakaim.fly.dev) |
| Nomes do KovaaK's | o catálogo usa os nomes e as categorias do benchmark Voltaic S5 (VT Pasu Novice S5, Static Clicking…); ids internos iguais ([ADR 0010](adr/0010-nomes-do-kovaaks-e-modelos.md)). Desde 25/11, `backend/lakaim/names.py` traduz na leitura os ids e os nomes antigos (Faísca, Grade, Órbita…) das sessões, notas de memória, histórico do chat e cartões antes de chegarem ao coach; o disco não é reescrito | nomes tirados da API do KovaaK's; `test_names.py` (paridade com `catalog.ts`); nos dados locais, 5 nomes antigos no disco e 0 na saída das ferramentas |
| Modelos | Sonnet 5.5 na análise e no agente gerador de mapas (o coach delega a geração) ([design](design-modelos.md)) | benchmark da geração: empate com o Opus a 40% do custo; evals da análise: Sonnet com prompt novo empata com o Opus |
| Custo do coach | breakpoint de cache móvel no laço, histórico do chat em janela estável, saídas de ferramenta enxutas, custo por pedido no log e nos evals ([design](design-custo.md), [ADR 0012](adr/0012-cache-movel-e-saidas-enxutas-no-coach.md)) | evals antes × depois no Sonnet 5.5, com o cache quente: leitura US$ 0,026 → 0,018 (−28%), chat com histórico −29%, mapa US$ 0,014 → 0,009 (−34%); mapa certo 100%, zero número sem origem, nota do mapa 4,22 → 4,47. Ainda não publicado |
| Mapas das playlists | 749 mapas das 101 playlists inscritas do dono, classificados no esquema do Lakaim e consultáveis pelo coach (`kind="mapa"`, `weakness`) ([design](design-mapas-kovaaks.md)) | chat real recomendou um mapa das playlists pelo nome exato |
| Mapas jogáveis | aba Mapas com os 749 mapas (busca e filtros), cada um jogável no motor por aproximação, com as regras à vista e o link para abrir no KovaaK's; botão Jogar nos mapas que o coach cita; variações do coach (`create_map_variant`) ([ADR 0011](adr/0011-mapas-do-kovaaks-jogaveis-por-aproximacao.md)) | robô: 749 convertidos sem valor fora da faixa, 33 jogados e analisados; 154 testes; aba conferida no navegador (desktop e celular). Ainda não publicado |

## O que falta (por prioridade)

1. **Gravar uma partida real de Valorant com o gravador 0.3.0, em janela sem
   borda**, para calibrar a detecção. A de 25/11 (0.2.0, tela cheia exclusiva)
   perdeu a tela aos 4,7 s ([design-gerador](design-gerador.md), [ADR 0004](adr/0004-partidas-gravadas-no-pc-comandadas-pelo-site.md)).
2. **Teste humano** de três coisas:
   - a avaliação completa com o mouse travado;
   - a tela cheia automática;
   - o Ctrl como tiro.
   Navegadores automatizados recusam pointer lock e tela cheia ([ADR 0008](adr/0008-sala-tela-cheia-e-duas-teclas-por-acao.md)).
3. **Publicar o gravador 0.3.0**: o Dockerfile já compila o `.exe` e o site o
   serve em `/download/lakaim-recorder.exe`, mas falta o deploy da Machine.
4. **Recalibrar a régua** quando houver jogadores reais ([ADR 0007](adr/0007-regua-provisoria-e-gamificacao-derivada.md)).
5. Material da submissão da Hacksgiving: vídeo curto e texto.
6. **Clareza do coach** (alvo dos evals): citar só os números do foco no elogio. Medir com `python -m evals.run --repeat 2` ([design-evals](design-evals.md)).
7. Depois da hackathon:
   - kill feed (abate real em vez do proxy);
   - o harness como ferramenta do agente;
   - um Sprite por jogador;
   - o card "antes × depois" para compartilhar;
   - adaptativo nas outras 8 famílias.

## Problemas conhecidos

- **Harness com os simulados atuais** (com predição e tremor): na Faísca
  adaptativa, iniciante e médio se sobrepõem. Por exemplo, a semente 5 do
  iniciante assenta em 20,8°/s, acima do pior médio (13,6°/s). O teste de
  regressão usa a fixture gravada com o modelo anterior e segue verde para a
  paridade da escada. Ver [design-adaptativo](design-adaptativo.md).
- **Algumas curvas da régua de tracking** têm degrau entre médio e bom: são só
  4 pontos por curva.
- **O "abate provável" das partidas** é um proxy: o inimigo some logo depois de
  um tiro em cima dele.
- **Dados antigos misturados**: a pasta do dono teve dados de um convidado antes
  de existirem códigos pessoais. Eles foram movidos para `lakaim-data/lixeira/`
  no Sprite.

## Como publicar

```powershell
.\sprite\deploy.ps1 -Sprite lakaim-joao -Connection <id do connector> -OwnerName "<nome do dono>"
fly deploy --app lakaim --remote-only --ha=false
```

O `deploy.ps1` compila o front, empacota o que o git conhece, acorda o Sprite,
envia o pacote e recria o serviço, mantendo o venv e os dados.

## Linha do tempo do desenvolvimento

Tudo aconteceu em 24/11/2026, numa sessão longa com o Claude Code.

| Etapa | Commit | O que entrou |
|---|---|---|
| 1. Plano | — | Hacksgiving exige agente num Sprite + connector. Escolha: aim trainer no navegador como demo, agente em Python com Claude, Machine para o site. |
| 2. Trainer v0.1 | `375a5cc` | React/canvas com Pointer Lock cru; análise Python contra o alvo real, herdando a cinemática do aimscope; 12 testes. |
| 3. Primeira sessão real | (no mesmo ciclo) | Expôs três erros de medida: reação (a mão ainda em movimento), antecipação (spawn previsível) e correções (eram reais, não ruído). Virou `trainer_version` 2 e 16 testes. |
| 4. Agente no Sprite | `f63f2f0` | Connector Anthropic, Sprite `lakaim-joao`, coach com ferramentas e memória, Machine pública em modo repasse com código de acesso. |
| 5. Catálogo e adaptativo | `ec0adc9` | 9 famílias próprias espelhando a Voltaic S5.5, aparência, hitsounds, robô que joga tudo (achou o bug das inversões), escada adaptativa na Faísca e harness. |
| 6. Gerador das partidas | `ec0adc9` | Gravador Rust com detecção pelo contorno e API local, duelos, gerador com raio adaptativo e ferramentas do agente. O agente expôs um overshoot falso de 7,6°. |
| 7. Deploy | `66321d3` | Acordar o Sprite antes do upload. Caminho público inteiro testado. |
| 8. Um coach por jogador | `b6afae8`, `6f37dd8` | Um amigo via os dados do dono: códigos pessoais e pastas separadas; as rotas de admin vazavam na Machine (corrigido e testado). |
| 9. Gamificação | `43e4b92` | Avaliação, Score e estrela, régua provisória dos benches com âncora no KovaaK's, trilha livre, hábito e liga por evolução. |
| 10. Sala e controles | `bbeb2e4` | Sala 3D, tela cheia no clique que abre, 2 teclas por ação. |
| 11. Documentação | (este commit) | ADRs 0001–0008, este arquivo e o README corrigido. |

Erros de entendimento que mudaram o rumo, registrados para não repetir:

- **"Cenários adaptativos" eram um gerador a partir das partidas.** A primeira
  versão foi uma escada de dificuldade. A escada virou peça do gerador
  ([ADR 0005](adr/0005-cenarios-como-especificacao-parametrica.md)).
- **"Clonar os mapas da Voltaic" virou um catálogo próprio.** Ele espelha as
  subcategorias, sem copiar cenários de terceiros.
