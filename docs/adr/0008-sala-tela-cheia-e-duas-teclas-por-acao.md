# 0008 — Sala em volta dos alvos, tela cheia no clique que abre e duas teclas por ação

Data: 2026-11-24 · Status: aceito (tela cheia e Ctrl ainda sem teste humano)

## Contexto

Pedidos do usuário:

- uma caixa para saber onde ficam as paredes;
- tela cheia automática quando a lição abre;
- teclas configuráveis, com **duas por ação**. Exemplo: atirar no clique e no
  Ctrl para segurar o tracking.

A arena era uma parede solta com grade. Ao virar a câmera, não havia referência
de limite.

## Decisão

1. **A sala** (`web/src/trainer/room.ts`) é uma caixa com parede da frente,
   chão, teto e laterais.
   - O tamanho sai do `spec.box` do cenário, com folga de 4 unidades.
   - Os polígonos são recortados no plano perto, no espaço da câmera, antes de
     projetar (`projectPoly`/`projectSeg` em `world.ts`), porque o chão e as
     laterais passam por trás da câmera.
   - Dá para desligar em Aparência.
2. **A tela cheia acontece no clique que abre o cenário** (`App.fullscreenNow`),
   não no clique da arena. O `requestFullscreen` **consome** a ativação do
   usuário, e o `requestPointerLock` logo depois, no mesmo clique, poderia falhar.
3. **Controles** (`web/src/trainer/keys.ts`, aba Controles):
   - **Ações**: atirar/segurar e recomeçar, cada uma com tecla principal e secundária.
   - **O que vale como bind**: teclado, clique direito e botões laterais. A
     tecla usa o `e.code` e, sem ele, o `e.key`.
   - **Duas teclas no mesmo tiro**: o tiro dispara quando a primeira desce e
     solta quando a última sobe. Assim dá para trocar de dedo sem soltar o tracking.
   - **Proteções durante a sessão**: sem menu de contexto e sem zoom por Ctrl+roda.
   - **Esc continua do navegador**: solta o mouse e interrompe a sessão.

## Justificativa

- A sala do tamanho da área de spawn mostra onde os alvos **podem** aparecer.
  Ela informa, além de enfeitar.
- O tiro como "conjunto de teclas apertadas" é o modelo mais simples que dá o
  comportamento de segurar com dois binds sem estado inconsistente.

## Consequências

- Navegadores controlados por automação (o painel do app e o Chrome via
  extensão) recusam tela cheia e pointer lock ("not granted"). Esses dois
  fluxos precisam ser confirmados por uma pessoa.
- Ctrl+W e atalhos parecidos do navegador não podem ser bloqueados.
