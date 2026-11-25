# Custo do coach: onde vão os tokens e o que foi cortado

Status: **no código** desde 25/11/2026, ainda não publicado. A decisão está no
[ADR 0012](adr/0012-cache-movel-e-saidas-enxutas-no-coach.md).

O dono achou o consumo de tokens do coach exagerado. Este documento mede onde
o gasto estava, o que mudou e prova que a qualidade ficou igual.

## Como medir

`agent.Result` soma, por pedido, os quatro campos de `usage` de cada ida:
`input_tokens` (preço cheio), `cache_creation_input_tokens` (gravação, 1,25×),
`cache_read_input_tokens` (leitura, 0,05× no Sonnet 5.5) e `output_tokens`
(inclui o thinking). Com eles calcula o custo (`llm.cost_usd`, tabela
`llm.PRICES`). Também guarda o `usage` de cada ida em `per_turn`.

- **No servidor:** o log tem uma linha por leitura (`coach <sessão>: …`), por
  chat (`chat: …`) e por mapa gerado (`gerador <gravação>: …`), com idas,
  ferramentas, os quatro números e o custo em US$.
- **Nos evals:** `evals/run.py` e `evals/gen_bench.py` gravam os quatro
  números, `per_turn` e `usd` por caso; o resumo tem custo médio por leitura e
  por chat.

Antes desta mudança só `input_tokens` e `output_tokens` eram somados. Como o
system já era cacheado, o `input_tokens` escondia ~11 mil tokens lidos do cache
por ida.

## Onde estava o gasto (linha de base, 25/11/2026, commit `ed1e669`)

Sonnet 5.5, esforço `medium`, evals com 10 casos × 2 e benchmark do gerador com
6 casos × 2.

**O prefixo fixo tem 11.210 tokens** (contados com `count_tokens`):

| Pedaço | Tokens |
|---|---:|
| playbook | 2.830 |
| catálogo (nomes do KovaaK's) | 1.092 |
| "Dado e conhecimento" (cartões e mapas) | 927 |
| as medidas | 881 |
| partidas de Valorant e cenários gerados | 639 |
| modo adaptativo | 511 |
| progresso, trilha e régua | 505 |
| regras, abertura e "o que prescrever" | 727 |
| **system** | **8.112** |
| as 12 ferramentas (~350 fixos de tool use + as definições) | 3.165 |

**Uma leitura típica** tem 3 idas: (1) `read_memory`, `get_session` e
`list_sessions` em paralelo, (2) `search_knowledge` e (3) a resposta. Custos:

| Parte | Tokens | US$ | Peso |
|---|---:|---:|---:|
| prefixo lido do cache (3 × 11,2 mil) | 33.600 | 0,0034 | 14% |
| histórico do laço reenviado a preço cheio (260 + 2,2 mil + 4,3 mil) | 6.800 | 0,0136 | 57% |
| saída (thinking, chamadas e a resposta de ~180 palavras) | 700–900 | 0,0080 | 33% |
| **leitura com o cache quente** | | **~0,024** | |
| gravar o prefixo quando o cache esfriou (> 5 min sem pedido) | 11.210 × 1,25 | +0,027 | |

**Achados:**

1. **O histórico do laço não tinha breakpoint.** A cada ida, tudo depois do
   system ia a preço cheio de novo: a mensagem inicial, as chamadas e os
   resultados de ferramenta. Esse era o maior gasto de uma leitura quente.
2. **As ferramentas já estavam no cache:** elas vêm antes do system na ordem do
   prompt, e o breakpoint do system guarda as duas.
3. **Saídas grandes de ferramenta:**
   - `search_knowledge` com `weakness` trazia ~5,5 mil caracteres. Os cartões de
     mapa vinham com `tags`, `measures`, `plays`, `confidence` e a mesma fonte
     em cada um; isso só serve à busca.
   - `get_session` do Flick trazia ~3,2 mil caracteres, e 1,9 mil eram o
     `by_distance` com p25, p75 e média de cada medida em cada faixa.
   - `get_duels` repetia o nome dos 12 campos em cada duelo (~2,6 mil
     caracteres com 8 duelos; até ~8,5 mil com 30).
4. **O chat** reconstruía as 12 últimas mensagens a cada pedido, com a janela
   andando de uma em uma. O começo do histórico mudava a cada mensagem e nada
   era reaproveitado entre pedidos.
5. **Gravar o prefixo frio** (US$ 0,027) é mais da metade de uma leitura fria.
   Isso depende do intervalo entre os pedidos, não do código.
6. **Cache local de respostas idênticas não rende.** A leitura já fica gravada
   por sessão (`coach.json`), e chats idênticos com o mesmo histórico não
   acontecem. O que havia era o `POST /api/sessions/{sid}/coach`, que refazia
   uma leitura pronta se fosse chamado. Agora ele devolve a gravada.

## O que mudou

| Mudança | Onde |
|---|---|
| **Breakpoint móvel**: a cada ida, `cache_control` no último bloco da última mensagem, numa cópia (o marcador não fica no histórico; são 2 ou 3 breakpoints por pedido, o máximo é 4). Cada ida lê do cache o que a anterior mandou. | `agent._with_tail_cache` |
| **Histórico do chat com janela estável**: anda de 4 em 4 mensagens (guarda de 9 a 12), com breakpoint no fim do histórico. O pedido seguinte lê o histórico do cache. | `agent._history_start`, `agent.chat` |
| `get_session`: `by_distance` só com n e medianas; o resumo sem a média | `tools._medians_by_bin`, `tools._drop_mean` |
| `search_knowledge`: cartões sem `tags` e `updated`; mapas sem título, medidas, jogadas, confiança e fonte (a fonte vai uma vez na nota); nota mais curta | `knowledge._public`, `knowledge.search` |
| `get_duels` em colunas (`columns` + uma lista por duelo) | `tools.get_duels` |
| `POST /api/sessions/{sid}/coach` devolve a leitura pronta em vez de refazer | `server.retry_coach` |
| Opção `LAKAIM_CACHE_TTL=1h` para o prefixo (padrão continua 5 min) | `agent._system` |
| Opção `LAKAIM_CHAT_EFFORT` (esforço só do chat; padrão = `LAKAIM_EFFORT`) | `agent.chat`, `agent.run(effort=)` |
| Medição completa: cache, custo e `per_turn` | `agent.Result`, `llm.cost_usd`, evals |

**O que ficou de fora, e por quê:**

- **Encolher o system** (por exemplo, mandar as seções de adaptativo e de
  partidas para a saída das ferramentas que as usam): economiza ~1,1 mil
  tokens por gravação fria (~US$ 0,003). Mas os evals não cobrem esses dois
  fluxos, então uma perda de qualidade ali passaria sem ninguém ver.
- **Playbook:** é o tom do coach (ADR 0009), medido pela nota de tom. Não se
  mexe nele por custo.
- **Trocar o modelo:** fica o Sonnet 5.5 (ADR 0010).

## Antes × depois

Mesmos casos, mesmo modelo (Sonnet 5.5, esforço `medium`), juiz Opus fixo.
"Quente" = o prefixo já estava no cache. "Frio" = o primeiro pedido depois de
5 min parado, que é o quente mais a gravação do prefixo (+US$ 0,027 no coach,
+US$ 0,004 no gerador).

**Como o custo foi calculado.** Os jogadores sintéticos são idênticos entre
rodadas, e as primeiras idas também. Então uma rodada lê do cache o que a
anterior gravou, coisa que não acontece com jogadores reais (a 2ª rodada
"depois" saiu por US$ 0,014 a leitura, otimista demais). Por isso o custo
abaixo é **reconstruído** a partir do total de tokens de cada ida (`per_turn`),
pela regra de produção:
- **antes:** cada ida lê o prefixo e paga o resto cheio;
- **depois:** a 1ª ida lê o prefixo e grava o resto; cada ida seguinte lê o que
  a anterior mandou e grava só a diferença.

Tokens por pedido (média):

| Pedido | | Entrada cheia | Cache gravado | Cache lido | Saída | Idas |
|---|---|---:|---:|---:|---:|---:|
| Leitura | antes (n=12) | 7.020 | 0 | 36.432 | 802 | 3,25 |
| | **depois (n=24)** | **0** | 2.980 | 35.655 | 735 | 3,04 |
| Chat (sem histórico) | antes (n=8) | 5.660 | 0 | 29.426 | 613 | 2,63 |
| | **depois (n=16)** | **0** | 3.279 | 32.796 | 654 | 2,75 |
| Mapa gerado | antes (n=12) | 4.115 | (prefixo frio) | 4.453 | 508 | 3 |
| | **depois (n=12)** | **8** | ~1.500 | ~6.100 | 477 | 3 |

Custo por pedido (Sonnet 5.5: US$ 2/M entrada, 2,50/M gravação, 0,10/M leitura,
10/M saída):

| Pedido | Antes, quente | **Depois, quente** | Antes, frio | **Depois, frio** |
|---|---:|---:|---:|---:|
| Leitura de sessão | US$ 0,0257 | **US$ 0,0184 (−28%)** | US$ 0,0526 | **US$ 0,0453 (−14%)** |
| Chat, primeira mensagem | US$ 0,0204 | **US$ 0,0180 (−12%)** | US$ 0,0473 | **US$ 0,0449 (−5%)** |
| Chat com 12 mensagens de histórico, 3 seguidas | US$ 0,0237/msg | **US$ 0,0168/msg (−29%)** | | |
| Mapa gerado | US$ 0,0138 | **US$ 0,0091 (−34%)** | US$ 0,0178 | **US$ 0,0131 (−26%)** |

- **Chat com histórico:** medido à parte, com 3 mensagens seguidas numa conversa
  de 12 mensagens, comparando o `chat()` antigo com o novo no mesmo laço
  (US$ 0,0712 → US$ 0,0504 no total). Os evals não têm histórico. Parte dessa
  diferença vem de idas a menos na 3ª mensagem (3 contra 2). O ganho que vem
  só da janela estável é ~1,2–1,5 mil tokens de histórico que deixam de ser
  regravados por mensagem, ~US$ 0,003.
- **Mapa gerado:** o custo depois vem das execuções frias, sem leitura cruzada
  (gravou 1,5 mil de mensagens e leu 4,4 mil + o prefixo da 1ª ida). O
  `get_duels` em colunas tem metade dos tokens.
- **Saída:** pouco mudou (−8% na leitura). Ela agora é ~40% do custo de uma
  leitura quente. O próximo corte seria aí (ver Esforço).

## Qualidade (evals sem regressão)

Coach (10 casos × 2 antes; 10 casos × 2 em duas rodadas depois):

| | Antes | Depois (média das 2 rodadas) | Rodadas anteriores (24/11) |
|---|---:|---:|---|
| mapa certo | 100% | **100%** | 100% |
| consultou o cartão certo | 90% | **90%** | 90% |
| respostas com número sem origem | 0 | **0** | 0 |
| critérios obrigatórios | 100% | **100%** | 100% |
| indica a medida a conferir | 100% | **100%** | 100% |
| diagnóstico (1–5) | 4,90 | 4,85 | 4,85–4,95 |
| nota do mapa (1–5) | 4,22 | **4,47** (4,28 e 4,67) | 4,22–4,44 |
| clareza (1–5) | 3,80 | 3,70 (3,60 e 3,80) | 3,80–4,00 |
| tom (1–5) | 4,45 | 4,30 (4,40 e 4,20) | 4,25–4,45 |
| palavras por resposta | 182 | 182 | |
| tempo por pedido | 7,4 s | 6,8 s | |

- As verificações automáticas (mapa, cartão, número sem origem) e os critérios
  ficaram iguais. A nota do mapa subiu.
- Clareza e tom oscilam ±0,2 entre rodadas iguais: as duas rodadas "depois",
  com o mesmo código, deram 3,60 e 3,80 de clareza. As médias ficam dentro da
  faixa das rodadas de 24/11.
- O tom vem do playbook, que não mudou. O modelo só vê de diferente as saídas
  de ferramenta mais curtas.

Gerador de mapas (6 casos × 2):

| | Antes | Depois |
|---|---:|---:|
| foco certo | 100% | **100%** |
| cenário criado | 100% | 100% |
| número sem origem | 0 | **0** |
| justificativa / clareza / utilidade | 3,67 / 3,75 / 3,42 | 3,83 / 3,83 / 3,42 |
| critérios obrigatórios | 75% | 75% |
| tempo | 5,6 s | 5,1 s |

Resultados: `backend/evals/resultados/20261125-121949` (antes),
`20261125-122614` e `20261125-122818` (depois), `20261125-122814` (esforço
low), `gen-20261125-121918` (antes) e `gen-20261125-122545` (depois).

## Esforço

Uma rodada com `--effort low` (10 casos × 2):

| | medium | low |
|---|---:|---:|
| saída da leitura (tokens) | 735 | 788 |
| saída do chat (tokens) | 654 | **512 (−22%)** |
| chat quente | US$ 0,0180 | **US$ 0,0141** |
| mapa certo (leitura) | 100% | 92% (1 erro em 12) |
| nota do mapa no chat | 4,58 | 4,17 |
| clareza / tom no chat | 3,88 / 4,56 | 4,12 / 4,62 |

- **Na leitura, `low` não economiza** e errou um mapa. A leitura fica em
  `medium`.
- **No chat, `low` corta 22% da saída** e manteve mapa certo, critérios e zero
  número inventado. Mas a nota do mapa veio mais baixa, com só 6 notas.
- **Decisão:** o padrão continua `medium`. `LAKAIM_CHAT_EFFORT=low` liga o
  esforço baixo só no chat. Antes de ligar, vale rodar `--effort low --repeat 3`
  nos casos de chat.

## TTL de 1 hora

Com o TTL padrão de 5 minutos, todo pedido depois de 5 min parado regrava o
prefixo de 11,2 mil tokens por US$ 0,028. Com `LAKAIM_CACHE_TTL=1h`, a
gravação custa US$ 0,045 (2×) e vale por uma hora.

- **Compensa** quando chegam 2 ou mais pedidos "frios para 5 min" dentro de uma
  hora: o jogador lê o resultado e conversa com intervalos de 5 a 60 min, ou
  vários convidados usam o coach ao mesmo tempo (o prefixo não tem dado do
  jogador, então é o mesmo para todos).
- **Perde US$ 0,017** quando o uso é um pedido isolado por hora.

A decisão depende do uso real. O padrão segue com 5 min, e a troca é só uma
variável no Sprite.

## Como repetir

```powershell
cd backend
$env:CLAUDE_API_KEY = [Environment]::GetEnvironmentVariable('CLAUDE_API_KEY','User')
.\.venv\Scripts\python.exe -m evals.run --variants com_cartoes --repeat 2   # ~US$ 1 (coach + juiz Opus)
.\.venv\Scripts\python.exe -m evals.gen_bench --models sonnet --repeat 2    # ~US$ 0,5
```

Os resultados com custo por caso ficam em `backend/evals/resultados/`.
