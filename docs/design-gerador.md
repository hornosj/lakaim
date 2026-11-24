# Gerador de cenários a partir das partidas de Valorant

Status: **funcionando de ponta a ponta** (24/11/2026), provado com gravação
sintética e com o gravador real nesta máquina. Ainda falta uma partida real de
Valorant.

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

## Como testar sem Valorant

- `lakaim.synth_recording` escreve os mesmos parquets do gravador, com duelos
  plantados, um ícone de HUD fixo e a faixa larga da área de trabalho. Os
  testes `test_recording.py`, `test_generator.py` e `test_recordings_api.py`
  exigem recuperar o que foi plantado.
- `npm run harness -- --spec <arquivo>` (ou `node … --spec`) põe os jogadores
  simulados para jogar um cenário gerado.
- O gravador compila no Docker (`recorder/docker-test.ps1`, os testes do
  `vision` em Linux; `-Exe` gera o `.exe` do Windows por MinGW), porque este PC
  não tem linker MSVC.

## O que falta

- Uma partida real de Valorant para calibrar a cor (a faixa HSV do vermelho do
  contorno é aproximada) e os limiares de forma.
- Ler a kill feed (quem ganhou o duelo); hoje `likely_kill` é um proxy.
- Distribuir o `lakaim-recorder.exe` (release no GitHub) e assinar o binário.
- Rodar o harness como ferramenta do agente no Sprite, para ele validar o
  cenário antes de publicar.
