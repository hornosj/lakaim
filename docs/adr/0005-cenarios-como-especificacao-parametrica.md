# 0005 — Todo cenário é uma especificação paramétrica que o mesmo motor roda

Data: 2026-11-24 · Status: aceito

## Contexto

Três demandas chegaram em sequência:

- clonar a lógica dos benchmarks da Voltaic, menos movement;
- cenários adaptativos;
- cenários **gerados pelo agente** a partir das partidas.

No aimscope, gerar mapa funcionava dentro do Claude Code, e a pergunta em
aberto era "como levar isso para produção" (sandbox, formato de arquivo do
KovaaK's).

## Decisão

1. **`ScenarioSpec`** (`web/src/trainer/catalog.ts`) descreve o cenário inteiro:
   - interação: `click`, `track` ou `hold-kill`;
   - alvos simultâneos, raio angular, vida e área de spawn (`box`);
   - movimento: `static`, `strafe`, `linear`, `smooth` ou `erratic`;
   - duração, modo `adaptive`, spawn por `offsets` e `source`.
   A sessão leva a spec inteira, e a análise não precisa conhecer o catálogo.
2. **Catálogo**: 9 famílias **originais** (Faísca, Grade, Trilho, Fio, Vespa,
   Órbita, Relâmpago, Esquiva e Ricochete), uma por subcategoria da Voltaic
   S5.5, em 3 níveis. Elas citam o equivalente no benchmark, mas não copiam
   nome nem arte.
3. **Adaptativo**: uma escada 2-para-cima/1-para-baixo, que converge para 70,7%.
   - O resultado é o **equilíbrio** do parâmetro, não o placar.
   - A mesma escada existe em TS e em Python, e a análise **refaz** a escada a
     partir dos resultados e confere se bate.
   - Detalhes em [design-adaptativo](../design-adaptativo.md).
4. **Gerado** (`backend/lakaim/generator.py`): os duelos de uma gravação mais a
   pontuação viram uma spec.
   - Os alvos nascem nos ângulos dos duelos, espelhados.
   - O movimento é o strafe medido, limitado a 85% do equilíbrio da Faísca adaptativa.
   - O foco pesa em dobro: `lentos`, `primeiro_tiro` ou `overshoot`.
   - O raio é **adaptativo**: parte de 3× a cabeça e a meta é a cabeça real (0,35° a 2,2°).
   - `validate()` barra spec fora dos limites antes de salvar.
   - Detalhes em [design-gerador](../design-gerador.md).
5. **O agente gera pela ferramenta `generate_scenario`**. Ele escolhe o foco
   pelos números dos duelos e explica a escolha.

## Justificativa

- Uma spec validada é dado, não código. O agente "cria mapas" sem sandbox e sem
  escrever arquivo de outro jogo, o que resolve a pendência do aimscope.
- Um motor só para catálogo, adaptativo e gerado: o harness e a análise valem
  para todos.
- Raio adaptativo: no tamanho real da cabeça, o cenário gerado ficava injogável.
  O harness mostrou 8% de acerto para o jogador "bom".

## Consequências

- Mudar o motor afeta todos os cenários de uma vez. O harness (`npm run harness`)
  e o teste de paridade da escada são a rede de proteção.
- O catálogo não tem movement nem os cenários exatos da Voltaic, de propósito.
