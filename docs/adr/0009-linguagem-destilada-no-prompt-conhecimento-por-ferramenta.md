# 0009 — A linguagem do coach é destilada no prompt; o conhecimento de mapas vem por ferramenta

Data: 2026-11-24 · Status: aceito; playbook, cartões e evals implementados

## Contexto

O dono quer o coach mais claro e humano, e quer que ele recomende os mapas
realmente ideais. A ideia inicial era um RAG com tudo o que a internet tem sobre
aim training e sobre como os coaches tratam os clientes, pesando o RAG e o
raciocínio do agente meio a meio.

Na ideia inicial há dois problemas de natureza diferente:

- **Estilo:** como falar. Precisa ser igual em toda resposta.
- **Conhecimento consultável:** qual mapa treina qual fraqueza, os
  pré-requisitos e quando subir de nível. Só uma parte dele é útil em cada
  resposta.

## Decisão

1. **A linguagem fica num playbook destilado** (`coach/playbook.py`).
   - Ele entra no fim do prompt de sistema, que é estável e cacheado.
   - Não é recuperado por busca: trechos soltos a cada pergunta deixariam o
     tom instável.
2. **O conhecimento de mapas virá por ferramenta.** Serão cartões estruturados
   com fonte e data, consultados por `search_knowledge` no laço do
   [ADR 0002](0002-coach-laco-de-ferramentas-proprio.md), em vez de entrar em
   toda chamada.
3. **No lugar do "50/50", papéis.**
   - O dado do jogador diagnostica *o quê* está errado, e vem 100% das
     ferramentas.
   - O conhecimento dá *como* treinar.
   - O agente junta os dois e cita os dois.
   - Quando eles discordam, o agente diz isso: no diagnóstico vale o dado; no
     método vale o consenso das fontes.
4. **Curadoria em vez de raspar a internet.**
   - As fontes são poucas e boas: aprendizagem motora, os documentos da Voltaic
     e os artigos do Aimlabs.
   - Delas se guardam a ideia e o link, nunca o texto copiado.
   - A lista está em [design-playbook](../design-playbook.md).

## Justificativa

- Um peso fixo entre RAG e agente não se implementa num LLM e não se mede.
  Papéis se auditam: cada número tem ferramenta de origem, e cada método terá um
  cartão de origem.
- Aim training tem muito folclore (prazo garantido, trocar de sens a cada
  platô). Raspar tudo traz ruído e problemas de termo de uso: o Discord proíbe
  raspagem, o Reddit restringe a API e há conteúdo pago dos coaches.

## Custos

- Cerca de 6,5 mil caracteres a mais no prompt de sistema. Eles ficam no
  prefixo cacheado, então pesam sobretudo na primeira chamada de cada janela do
  cache.
- O playbook é texto mantido à mão. Mudar o tom exige editar o arquivo e
  conferir com uma leitura real.

## Implementação

- Playbook: `coach/playbook.py`, ver [design-playbook](../design-playbook.md).
- Cartões e `search_knowledge`: `coach/cards.json` e `coach/knowledge.py`, ver [design-conhecimento](../design-conhecimento.md).
- Evals: `backend/evals/`, ver [design-evals](../design-evals.md). Na rodada 2, o mapa certo saiu em 100% dos casos com cartões contra 89% sem.
