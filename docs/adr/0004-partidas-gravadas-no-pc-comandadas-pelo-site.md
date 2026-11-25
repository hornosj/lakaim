# 0004 — Partidas de Valorant gravadas no PC do jogador, comandadas pelo site

Data: 2026-11-24 · Status: aceito (falta a calibração com uma partida real)

## Contexto

O usuário quer cenários que nasçam do jogo de verdade: "baseado nas vods de
valorant e na própria pontuação", com "interação direta com o gravador Rust".
O navegador não lê o mouse fora da aba nem a tela do jogo. O aimscope já tinha
um gravador Rust de Raw Input a 1000 Hz com relógio QPC.

## Decisão

1. **`lakaim-recorder.exe`** (`recorder/`, workspace com os crates `vision`,
   `session`, `capture`, `cli` e `agent`):
   - grava Raw Input e a tela por DXGI Desktop Duplication, no **mesmo relógio QPC**;
   - é um observador externo, como o OBS: o processo do jogo não é tocado.
2. **O inimigo é achado pela cor do contorno** (vermelho, roxo ou amarelo),
   **no próprio PC** (`crates/vision`, 0,49 ms por quadro em 1080p).
   - Só as caixas vão para o disco (`enemies.parquet`). **Nenhum vídeo sai do PC.**
3. **O site comanda o gravador** por uma API HTTP local (`tiny_http` em `127.0.0.1:47800`):
   - aceita só as origens permitidas;
   - responde ao preflight do Private Network Access;
   - o site inicia, para, lista e envia a gravação ao Sprite.
4. No Sprite (`backend/lakaim/recording.py`), as caixas viram **trilhas no espaço
   do mundo** e depois **duelos**:
   - a câmera é interpolada no instante do quadro;
   - três filtros barram falso inimigo: a forma, o HUD estático e a persistência de pelo menos 80 ms;
   - o overshoot é medido contra a cabeça daquele instante.
5. **Compilação** por Docker: testes em Linux e cross-compile MinGW para o
   `.exe`. Esta máquina não tem o linker MSVC.

## Justificativa

- Só o PC enxerga o jogo. Detectar lá e mandar só caixas resolve banda e
  privacidade de uma vez.
- A API local deixa o gravador sem interface. O site é a única tela que o
  jogador usa.

## Consequências

- A detecção depende da cor do contorno configurada no jogo e da janela sem
  borda. **Ainda não foi calibrada com uma partida real**: só com gravação
  sintética e com o gravador real nesta máquina.
- O kill feed não é lido. O "abate provável" é um proxy: o inimigo some logo
  depois de um tiro em cima dele.
- Distribuir o `.exe` (release no GitHub) ainda está pendente.

## Revisão de 25/11/2026: a primeira partida real

A partida deu 0 duelos porque a captura de tela do gravador 0.2.0 parou aos
4,7 s de 303 s. O Valorant estava em tela cheia exclusiva, e o gravador
desistia no primeiro `DXGI_ERROR_ACCESS_LOST`. A decisão continua de pé:

- O gravador 0.3.0 reabre a captura e segue o monitor do jogo. Ele mede o tempo
  sem tela, faz um censo de cor (sem vídeo) e lê o modo de tela nas configurações
  locais do Valorant.
- O site explica a causa quando dá 0 duelos e serve o `.exe`
  (`/download/lakaim-recorder.exe`, compilado no Dockerfile). O repositório é
  privado, e por isso o release do GitHub não serve para o download.
- Mandar o VOD ao site foi avaliado e recusado: privacidade, ~1 GB por partida,
  custo no Sprite e pior precisão (o croma 4:2:0 borra o contorno; o vídeo não
  está no relógio QPC). Ver [design-gerador](../design-gerador.md).
