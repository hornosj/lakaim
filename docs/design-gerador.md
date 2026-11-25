# Gerador de cenários a partir das partidas de Valorant

Status: **funcionando de ponta a ponta** (24/11/2026), provado com gravação
sintética e com o gravador real nesta máquina. A primeira partida real (25/11)
deu 0 duelos; a causa e o conserto estão abaixo. Falta uma partida real com o
gravador 0.3.0 em janela sem borda.

## O fluxo

```
Valorant (janela sem borda)
   │  Raw Input 1000 Hz + tela por DXGI, no mesmo relógio QPC
   ▼
lakaim-recorder.exe (recorder/, no PC do jogador, http://127.0.0.1:47800)
   │  mouse.parquet + enemies.parquet (caixas da cor do contorno) + manifest
   │  o SITE comanda: gravar, parar, listar, baixar
   ▼
site (lakaim.fly.dev) → Machine (repasse) → Sprite
   │  recording.py: caixas → trilhas → duelos
   │  generator.py: duelos + pontuação → ScenarioSpec (validada)
   │  coach: lê os duelos, escolhe o foco, gera e explica
   ▼
"Gerados para você" → o motor do navegador roda a especificação
```

## Decisões

- **Inimigo pela cor do contorno, no PC do jogador** (`recorder/crates/vision`).
  O Valorant pinta o contorno de uma cor fixa (vermelho, roxo ou amarelo). O
  gravador varre 80% central da tela, junta as células da cor em caixas e grava
  só as caixas. Nenhum vídeo sai do PC. É observação externa (o mesmo Desktop
  Duplication do OBS), e o processo do jogo não é tocado. Custa 0,49 ms por
  quadro em 1080p.
- **Três filtros contra falso inimigo** (`recording.py`). A forma: mais alto
  que largo e menor que 25% da tela; as faixas vermelhas da área de trabalho
  caíram todas aqui. O HUD: o que fica parado na tela enquanto a câmera gira.
  A persistência: pelo menos 80 ms.
- **Trilhas no espaço do mundo**: a câmera **interpolada no instante do
  quadro** mais o ângulo da caixa. Pegar a amostra de 1 ms mais próxima
  inventava troca de lado durante os flicks (bug achado e corrigido com teste).
- **Overshoot contra a cabeça daquele instante**, até 300 ms depois de chegar
  nela. Contra a posição inicial, acompanhar um inimigo em strafe virava 7,6°
  de "overshoot"; foi o agente que expôs isso, ao reportar o número.
- **O cenário gerado adapta o TAMANHO do alvo.** O harness mostrou que a cabeça
  real (0,26° a 0,35°) com strafe é injogável: o jogador simulado "bom" acertou
  8%. O alvo começa em 3× a cabeça e a escada (a do adaptativo) encolhe a cada
  dois acertos. O resultado é o raio de equilíbrio, e a meta é a cabeça real.
  Jogadores simulados: iniciante 0,99°, médio 0,79°, bom 0,59°, elite 0,42°,
  todos com 71–75% de sucesso.
- **O LLM escolhe o foco; os números saem dos duelos.** Os focos possíveis são
  todos, lentos, primeiro tiro e overshoot. As regras aplicadas vão escritas no
  próprio cenário (`source.rules`) e aparecem para o jogador.

## A primeira partida real (25/11/2026): 0 duelos

A gravação `valorant_2026-11-25_12-04-53` (gravador 0.2.0, amarelo, 303 s) tinha
192 KB e nenhuma caixa. A causa está nos dados:

- `screen_stats.json`: **1341 quadros em 4,3 s**. O último quadro foi aos 4,7 s.
  O mouse seguiu até 303 s, com cliques em todos os blocos de 10 s.
- A luminância da tela muda aos ~3 s (a troca do site para o jogo) e a captura
  acaba logo depois.
- O `GameUserSettings.ini` do Valorant: `PreferredFullscreenMode=0`, a **tela
  cheia exclusiva** (1 = sem borda, 2 = janela).
- O laço do `screen.rs` fazia `break` no primeiro `DXGI_ERROR_ACCESS_LOST`.
  Esse erro sai em toda troca de modo de tela. A captura morria em silêncio e
  ninguém avisava.

Não era a cor nem os filtros: o detector de amarelo nunca viu um quadro do jogo.

O que mudou (gravador 0.3.0):

- **A duplicação é reaberta** depois do `ACCESS_LOST` (a cada 250 ms até voltar).
  Ela segue o monitor da janela em tela cheia que está em primeiro plano (o
  jogo), e não o "monitor 0". O tempo sem tela vai para `screen_stats.json`
  (`lost_s`, `access_lost`, `reopens`, `last_error`, `outputs`).
- **Censo de cor** (`hue_hist`): os pixels de cor viva por faixa de 10° de
  matiz, num quadro a cada 15. Calibra a cor do contorno sem que nenhum vídeo
  saia do PC.
- **`sw`/`sh` por caixa** no `enemies.parquet`: o monitor pode mudar no meio.
- **O modo de tela do Valorant** é lido do `GameUserSettings.ini` (só leitura de
  arquivo). O `/status` o devolve, e o site avisa antes de gravar. Ele também
  vai para o manifest (`game_window_mode`).
- **`/status` com a saúde da tela ao vivo** (`screen`: capturando, quadros, caixas,
  segundos desde o último quadro, último erro). O site avisa no meio da partida.
- `recording.diagnose()` explica no site, do mais grave para o menos:
  - a tela parou ou teve buracos;
  - nenhum contorno da cor foi visto (o censo separa "cor errada no jogo" de "faixa precisa de ajuste");
  - caixas sem forma de pessoa;
  - nenhuma trilha;
  - poucos duelos.

  O `/generate` repete a causa no 422.
- O `.exe` sai do Dockerfile (estágio `recorder`) e é servido em
  `/download/lakaim-recorder.exe`. O repositório é privado, e um asset de release
  do GitHub exigiria token.

### Por que não mandar o VOD para o site analisar

O dono sugeriu. A recomendação é **manter o ADR 0004** (nenhum vídeo sai do PC),
porque a falha não era de análise e o VOD pioraria a precisão:

| | Caixas (hoje) | VOD |
|---|---|---|
| Privacidade | só retângulos | a partida inteira: nicks, chat, notificações na tela |
| Upload | ~200 KB a poucos MB por partida | 1080p60 a ~6 Mbps: ~1,3 GB em 30 min (9 min de upload a 20 Mbps) |
| Custo no Sprite | ~0 (parquet pequeno) | decodificar e varrer ~100 mil quadros por partida, mais o disco |
| Precisão | quadro bruto no relógio QPC do mouse | o croma 4:2:0 do H.264 borra justo o contorno fino e colorido; o tempo do vídeo não é o QPC e precisa de alinhamento |
| A favor do VOD | — | reprocessar com outro detector depois, depurar vendo a imagem, ler o kill feed |

Se a cor ainda falhar com a captura funcionando, o próximo passo é o censo de cor
já gravado e, se não bastar, **amostras opcionais e locais** (alguns recortes
salvos no PC, enviados só se o jogador quiser), e não o VOD inteiro.

## Como testar sem Valorant

- `lakaim.synth_recording` escreve os mesmos parquets do gravador, com duelos
  plantados, um ícone de HUD fixo e a faixa larga da área de trabalho. Também
  reproduz a falha de 25/11 (`screen_until_ms`, `app_version="0.2.0"`), a cor sem
  contorno (`enemies=False` + `stats_extra={"hue_hist": ...}`) e a largura por caixa. Os
  testes `test_recording.py`, `test_generator.py` e `test_recordings_api.py`
  exigem recuperar o que foi plantado.
- `npm run harness -- --spec <arquivo>` (ou `node … --spec`) põe os jogadores
  simulados para jogar um cenário gerado.
- O gravador compila no Docker (`recorder/docker-test.ps1`, os testes do
  `vision` em Linux; `-Exe` gera o `.exe` do Windows por MinGW), porque este PC
  não tem linker MSVC.
- `LAKAIM_SCREEN_DROP_EVERY_S=3` faz o gravador derrubar a duplicação a cada 3 s,
  pelo mesmo caminho do `ACCESS_LOST`. Provado em 25/11: 3 quedas, 3 reaberturas,
  0,25 s sem tela.
- `.claude/launch.json` tem duas configurações de teste:
  - `lakaim-gravador-teste`: backend na 8020, sem código de acesso, com dados em `%TEMP%\lakaim-teste\data`;
  - `lakaim-recorder-teste`: gravações em `%TEMP%\lakaim-teste\sessions`, aceitando a origem da 8020.

## O que falta

- Uma partida real com o gravador 0.3.0, **em janela sem borda**, para calibrar a
  cor (as faixas HSV são aproximadas; o `hue_hist` da gravação diz se o amarelo
  cai na faixa de 48° a 66°) e os limiares de forma. Falta ver também se a tela
  cheia exclusiva entrega quadros depois da reabertura.
- O mouse da partida de 25/11 veio a ~125 Hz (intervalo mediano de 8,0 ms entre
  movimentos, |dx| médio de 42 counts). O mouse pode estar configurado a 125 Hz,
  ou o Windows pode estar agrupando o Raw Input de um app em segundo plano.
  Conferir no software do mouse antes de culpar o gravador.
- Ler a kill feed (quem ganhou o duelo); hoje `likely_kill` é um proxy.
- Assinar o binário (hoje o SmartScreen avisa; o site explica o "Executar assim mesmo").
- Rodar o harness como ferramenta do agente no Sprite, para ele validar o
  cenário antes de publicar.
