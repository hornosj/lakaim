# 0002 — O coach é um laço de ferramentas próprio, e todo número vem de uma ferramenta

Data: 2026-11-24 · Status: aceito

## Contexto

O aimscope tinha o coach em Clojure: um modo determinístico (skills, resíduo,
GOAP) e um agente Embabel com LLM aditivo. Três runtimes (Rust, Python e
Clojure) eram caros de manter e de colocar num Sprite. O usuário preferiu
Python.

O risco central de um coach de LLM é **inventar número**: elogiar uma reação
que não foi medida ou citar uma melhora que não aconteceu.

## Decisão

1. **Python, SDK oficial `anthropic`, laço manual** (`backend/lakaim/coach/agent.py`).
   - Modelo `claude-opus-5-5` (`LAKAIM_MODEL`), `thinking: adaptive` e esforço `medium`.
   - Até 10 idas ao modelo por pedido e 16 000 tokens de saída.
   - O prompt de sistema vai com `cache_control` para reaproveitar o cache.
2. **Ferramentas que só leem números reais** (`coach/tools.py`):
   - sessões: `list_sessions`, `get_session`, `get_trials`, `compare_sessions`;
   - partidas: `list_recordings`, `get_duels`;
   - progresso: `get_progress`;
   - memória: `read_memory` e `remember`, com no máximo 600 caracteres por nota;
   - ação: `generate_scenario`.
3. **Regra 1 do prompt** (`coach/prompts.py`): todo número citado vem de uma
   ferramenta nesta conversa. O que não foi medido é dito como não medido.
4. A leitura de cada sessão roda **em segundo plano**. A tela de resultado
   mostra as medidas na hora e a leitura chega depois (status `pending`, `done`,
   `error` ou `limit`).
5. A memória é um `memory.jsonl` por jogador, com notas duráveis curtas. Não há
   banco vetorial.

## Justificativa

- Um laço de ~100 linhas dá controle total do custo (teto de idas, teto diário
  dos convidados) e do formato. Não há runtime extra no Sprite.
- Medir é trabalho do sensor e redigir é trabalho do modelo. Separar os dois
  torna o coach auditável: cada número na tela tem uma ferramenta de origem.
- O Claude Agent SDK e os Managed Agents foram considerados. Ficaram de fora
  porque o agente precisa morar no Sprite, por causa do disco e do connector
  ([0001](0001-agente-no-sprite-machine-so-repassa.md)), e porque um laço com 10
  ferramentas não pede orquestração.

## Consequências

- Mudar uma medida exige atualizar a descrição dela no prompt. O prompt é a
  documentação que o modelo lê.
- Os testes do coach rodam com um cliente falso (`tests/test_coach.py`). O
  modelo de verdade só foi exercitado à mão, no Sprite.
