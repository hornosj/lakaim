# 0003 — Medir o mecanismo do movimento contra o alvo real, no navegador

Data: 2026-11-24 · Status: aceito

## Contexto

O aimscope gravava o mouse cru (Raw Input) durante o KovaaK's e cruzava com o
CSV de estatísticas. Sabia **como** a mão se movia, mas não **para onde** devia
ir: não conhecia a posição dos alvos. Para a demo da hackathon, ninguém ia
instalar um gravador. Precisava funcionar no navegador.

## Decisão

1. **O aim trainer roda no navegador**: React, TypeScript e canvas.
   - Pointer Lock com `unadjustedMovement`, que dá o count cru sem a aceleração do sistema.
   - O movimento é lido por `pointerrawupdate`.
   - A câmera e os alvos ficam numa parede 3D (`web/src/trainer/world.ts`).
   - A sessão leva o mouse cru, os cliques, os alvos e a trajetória deles (schema 1, `types.ts`).
2. **A análise é contra o alvo real** (`backend/lakaim/analyze.py`, `trials.py`,
   `spec_analysis.py`). A cinemática vem do aimscope: reamostragem,
   Savitzky-Golay, bouts e tremor. Por alvo:
   - **Reação**: do alvo nascer até o movimento **rumo a ele** começar. Não
     vale qualquer movimento, porque a mão ainda estava em movimento quando o
     alvo nasceu (achado na primeira sessão real).
   - **Antecipação**: o movimento rumo ao alvo antes de 100 ms é aposta. Ela é
     contada à parte e não entra na reação.
   - **Correções**: submovimentos que deslocam a mira pelo menos 0,2° (líquido)
     e têm proeminência de pelo menos 30% do pico. Abaixo disso é tremor.
   - **Tracking**: inversões do alvo com velocidade nos dois lados (±40 ms) e o
     atraso ao realinhar.
3. **Spawn relativo à mira** (`trainer_version` 2). No retângulo fixo da v1, o
   alvo da borda previsivelmente vinha do outro lado, e "antecipar" virava
   estratégia.
4. **Toda medida tem teste com sessão sintética** de propriedade conhecida. As
   sintéticas imitam a mão real: 0,028°/count, tremor de ±4 counts e a mão ainda
   em movimento quando o alvo nasce.

## Justificativa

- Saber a posição do alvo a cada milissegundo é o que transforma "a mão se
  mexeu" em "a mão errou a direção por 12°" ou "passou 0,8° do centro". É isso
  que o coach precisa para prescrever.
- No navegador, a barreira de entrada é zero. A precisão vem do Pointer Lock
  cru, que no Chrome e no Edge entrega o count do mouse.

## Consequências

- O Firefox não tem `pointerrawupdate` e aplica a aceleração do sistema. A
  sessão registra o evento usado e se o `unadjustedMovement` foi aceito, e a
  qualidade aparece na tela.
- Mudou uma medida? `python -m lakaim.reanalyze` refaz o histórico guardado.
- Erros que a primeira sessão real expôs e que viraram testes: a reação, as
  correções que eram tremor e as inversões perdidas.
