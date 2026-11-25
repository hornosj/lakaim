# Modelos do coach: Sonnet 5.5 na análise e na geração

Status: **no código** desde 24/11/2026. A decisão está no
[ADR 0010](adr/0010-nomes-do-kovaaks-e-modelos.md).

## Os dois papéis

| Papel | Onde | Modelo (variável) | Ferramentas |
|---|---|---|---|
| Análise: leitura de cada sessão e chat | `agent.run` / `coach_session` / `chat` | `claude-sonnet-5-5` (`LAKAIM_MODEL`), esforço `medium` (`LAKAIM_EFFORT`) | medidas, progresso, memória, `search_knowledge`, `generate_scenario` |
| Geração de mapas a partir de uma partida | `agent.generate_map` | `claude-sonnet-5-5` (`LAKAIM_GEN_MODEL`) | `list_recordings`, `get_duels`, `create_scenario` |

**A delegação:** o coach de análise não gera mapa sozinho.
- A ferramenta `generate_scenario` chama o **agente gerador**. Ele tem prompt
  próprio (`prompts.GEN_SYSTEM`), lê os duelos, escolhe o foco, cria o cenário
  e escreve a explicação.
- O coach repassa a explicação ao jogador.
- Se algum dia o Opus voltar para a geração, basta trocar
  `LAKAIM_GEN_MODEL`.

## Benchmark da geração (`evals/gen_bench.py`)

**Como funciona:**
- 6 partidas sintéticas (`synth_recording`), cada uma com o problema plantado
  nos duelos: chegada lenta, overshoot, primeiro tiro fora do corpo, um caso
  misto, um pedido do jogador que contradiz os números, e uma partida limpa.
- Cada caso roda 3 vezes por modelo.
- **Gabarito:** o foco certo.
- **Juiz:** o Opus, igual para os dois, avalia a explicação.

| | Sonnet 5.5 | Opus 5.5 |
|---|---|---|
| foco certo | 89% (100% com o caso limpo corrigido) | 89% (100%) |
| cenário criado e válido | 100% | 100% |
| números sem origem | 0 | 0 |
| justificativa / clareza / utilidade (1–5) | 3,61 / 3,72 / 3,44 | 3,78 / 3,67 / 3,50 |
| tempo por mapa | **5,7 s** | 8,6 s |
| custo por mapa | **US$ 0,013** | US$ 0,031 |

**Sobre o caso limpo:** a partida tinha 393 ms até a cabeça, colado no limiar
de ~400 ms do prompt. Os dois modelos escolheram "lentos" 2 vezes em 3. O caso
foi corrigido para ~320 ms, e os dois acertaram 3 de 3. **Decisão: Sonnet**,
com a mesma qualidade, menos da metade do custo e mais rápido.

## A análise no Sonnet (`evals/run.py`, 10 casos × 2, juiz Opus fixo)

| | Opus (prompt anterior) | Sonnet (prompt anterior) | **Sonnet (prompt novo)** | Sonnet, esforço high |
|---|---|---|---|---|
| mapa certo | 100% | 94% | **100%** | 100% |
| consultou o cartão certo | 90% | 55% | **90%** | 90% |
| diagnóstico / mapa | 4,95 / 4,39 | 4,85 / 4,22 | **4,95 / 4,44** | 4,85 / 4,33 |
| clareza / tom | 3,90 / 4,35 | 3,85 / 4,30 | 3,85 / 4,25 | 3,85 / 4,40 |
| critérios obrigatórios | 100% | 95% | **100%** | 100% |
| números sem origem | 0 | 0 | 0 | 0 |
| tempo / tokens de entrada | 12,8 s / 12,7 mil | 7,5 s / 6,0 mil | **7,1 s / 5,1 mil** | 9,7 s / 8,5 mil |

**O que separava os dois era a consulta aos cartões.** O Sonnet usa
ferramentas com menos vontade, e só consultava o cartão certo em 55% dos casos.
- **A correção:** uma regra explícita no prompt ("SEMPRE consulte os cartões
  antes de prescrever: … `weakness=<id>` … Prescrição sem essa consulta é
  erro").
- **O resultado:** o Sonnet empatou ou superou o Opus em tudo, a cerca de um
  quarto do custo.
- O esforço `high` não ajudou e deixou o coach mais lento.

**Atenção às comparações antigas:** antes de 24/11 21h, o juiz recebia os ids
internos ("grade", "faisca") como mapa adequado. Depois da renomeação para os
nomes do KovaaK's, isso derrubou a nota do mapa à toa. O juiz agora recebe os
nomes do KovaaK's (`evals/run.py`, `FAMILY_NAMES`), e a rodada com o juiz
antigo foi descartada.
