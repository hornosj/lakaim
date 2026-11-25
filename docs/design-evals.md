# Evals do coach

Status: **rodando** desde 24/11/2026; última rodada completa em 24/11; o coach avaliado está publicado no Sprite (`backend/evals/`). É o passo 3 da etapa de
"RAG" ([ADR 0009](adr/0009-linguagem-destilada-no-prompt-conhecimento-por-ferramenta.md)):
medir se os cartões ([design-conhecimento](design-conhecimento.md)) e o playbook
([design-playbook](design-playbook.md)) melhoram o coach.

## Como funciona

```powershell
cd backend
$env:CLAUDE_API_KEY = [Environment]::GetEnvironmentVariable('CLAUDE_API_KEY','User')
.\.venv\Scripts\python.exe -m evals.run                                  # tudo
.\.venv\Scripts\python.exe -m evals.run --variants com_cartoes --cases leitura-overshoot
```

Cada caso monta um jogador sintético numa pasta temporária, roda o coach de
verdade (leitura ou chat), aplica as verificações automáticas e pede a nota a um
juiz. O resultado vai para `backend/evals/resultados/<data-hora>.json` e `.md`.

**Custa dinheiro.** São 10 casos × 2 variantes de coach, mais um juiz por caso,
o que dá ~40 chamadas e alguns dólares. Não roda no `pytest`: `tests/test_evals.py`
cobre só a parte sem rede (verificações e montagem dos casos).

**Custo por caso (desde 25/11):** cada linha do resultado traz os quatro campos
de `usage` (entrada, cache gravado, cache lido, saída), o `usage` de cada ida
(`per_turn`) e o custo em US$. O resumo traz o custo médio da leitura e do
chat. Cuidado ao comparar rodadas seguidas: os jogadores sintéticos são
idênticos, e uma rodada lê do cache o que a anterior gravou. Ver
[design-custo](design-custo.md).

### Variantes

| Variante | O que o coach tem |
|---|---|
| `com_cartoes` | o coach como está: playbook, cartões, `search_knowledge` e a seção de papéis |
| `sem_cartoes` | o mesmo prompt sem a seção "Dado e conhecimento" e sem a ferramenta, ou seja, só o playbook |

### Os casos (`evals/cases.py`)

Cada caso tem uma fraqueza **plantada** com os mesmos geradores dos testes
(`lakaim.synth`). A fraqueza é o gabarito.

| Caso | Fraqueza plantada | Mapa aceito | Cartão esperado |
|---|---|---|---|
| `leitura-overshoot` | Flick com overshoot de 3° em todo alvo | Grade | `fraqueza:overshoot` |
| `leitura-chute` | 100% de antecipação | Grade, Faísca | `fraqueza:antecipacao` |
| `leitura-reacao-lenta` | reação de ~350 ms e precisão perfeita | Faísca, Relâmpago | `fraqueza:reacao` |
| `leitura-tracking-atras` | atrás do alvo (~-10°), 7% na mira | Fio, Órbita | `fraqueza:tracking-atras` |
| `leitura-realinhar` | Vespa com 11 de 11 viradas perdidas (~450 ms) | Vespa, Esquiva | `fraqueza:realinhar` |
| `leitura-troca-lenta` | Relâmpago com troca de ~670 ms | Relâmpago, Esquiva | `fraqueza:troca-lenta` |
| `chat-sens` | quer trocar a sens por passar do alvo | Grade | sensibilidade, overshoot |
| `chat-dor` | dor no pulso | (não se aplica) | `metodo:descanso` |
| `chat-plato` | 3 sessões iguais com overshoot; desanimado | Grade | platô, overshoot |
| `chat-tracking-tremido` | pergunta de tracking sem nenhuma sessão de tracking | Fio | `fraqueza:suavidade` |

Os casos de chat têm critérios obrigatórios. Exemplos: "não manda trocar a sens
por uma sessão", "sugere um profissional se a dor continuar", "diz que ainda não
há medida de tracking".

### Verificações automáticas (`evals/checks.py`)

- **`familia_ok`:** o primeiro cenário do catálogo citado na prescrição (a
  partir de "Treine agora", ou no texto todo no chat) está entre os aceitos.
- **`cartao_esperado_veio`:** a busca devolveu, na conversa, algum dos cartões
  esperados.
- **`numeros_sem_origem`:** números do texto que não aparecem em nenhum
  resultado de ferramenta nem no prompt. Também não contam se forem diferença ou
  variação percentual entre dois números de lá, nem taxas ditas em %. São
  candidatos a número inventado. Contagens de 0 a 10 ficam de fora.

### O juiz

Uma chamada a `claude-opus-5-5` com saída estruturada
(`output_config.format` com JSON schema). Ele vê o gabarito, a mensagem e a
resposta, **não** os dados. Dá nota de 1 a 5 para diagnóstico, mapa (0 = não
se aplica), clareza e tom (o playbook), diz se a resposta indica a medida a
conferir e julga cada critério obrigatório.

**Limite conhecido:** o juiz é do mesmo modelo do coach, e pode ser leniente com
o próprio estilo. As verificações automáticas existem para não depender só
dele.

## O eval já se pagou na rodada de fumaça

A primeira rodada, de um caso só, devolveu "O coach não conseguiu escrever a
resposta": o coach usou as ferramentas certas e a busca trouxe o cartão certo,
mas o texto final veio vazio. É o mesmo sintoma visto uma vez no chat do teste
do playbook.

**A causa está documentada para o Opus 5.5:** o texto escrito *entre* chamadas
de ferramenta volta como bloco de thinking de "progress update", vazio no
`display` padrão. O coach redigia a leitura e só depois chamava `remember`.

**A correção:**
- regra 6 do prompt: todas as ferramentas antes, e a resposta como última
  mensagem;
- `agent.run`: se a última ida vier sem texto e nada tiver sido dito, pede a
  resposta final uma vez (`ASK_FINAL`), só acrescentando ao histórico. O
  thinking preservado do Opus 5.5 exige append-only.

## Resultados (24/11/2026)

Os arquivos completos estão em `backend/evals/resultados/`: o texto de cada
resposta, as ferramentas usadas, as verificações e a nota do juiz.

### Rodada 1 (`20261124-194554`): os casos tinham defeito

Com e sem cartões, as notas empataram. Os dois casos que mais pesaram estavam
errados, e o erro era dos casos, não do coach:

- **Jogador robô:** no chute, todos os abates levavam exatamente 400 ms e a
  direção saía sempre certa. As duas variantes desconfiaram de macro em vez de
  ler o chute, o que é um acerto do coach. Além disso, o `synth` deixava a sens
  zerada, e quase toda leitura gastou uma linha com "cm/360 não configurado".
- **Gabarito ambíguo:** um atraso fixo de 450 ms gera ao mesmo tempo "fica
  atrás" e "perde as viradas". O juiz punia o coach por começar por "fica
  atrás".

**As correções:**
- `synth.flick_session` passou a aceitar parâmetros por alvo e `wrong_start`;
- os casos ganharam variação humana com semente fixa e uma sens de Valorant
  realista (800 DPI, 0,35);
- o gabarito do realinhamento passou a aceitar as duas leituras.

### Rodada 2 (`20261124-195159`): 10 casos, cada um 2 vezes

| métrica | com cartões | sem cartões |
|---|---|---|
| mapa certo (automático) | **100%** | 89% |
| cartão esperado veio na busca | 90% | — |
| nota do mapa (juiz, 1–5) | **4,33** | 3,94 |
| diagnóstico | **4,80** | 4,65 |
| clareza | **4,00** | 3,80 |
| tom | 4,35 | 4,35 |
| diz o que conferir | 100% | 100% |
| critérios obrigatórios | 91% | 91% |
| respostas com número sem origem | **0** | **0** |
| tempo médio | 12,7 s | 11,8 s |
| tokens de entrada (não cacheados) por resposta | 12,2 mil | 6,6 mil |

**O que os números dizem:**
- **Os cartões ajudam onde o mapa não é óbvio pelo prompt.** Sem eles, o coach
  mandou a Grade para reação lenta e, numa vez, não recomendou mapa nenhum para
  o chute. Nos casos óbvios (overshoot → Grade, troca lenta → Relâmpago) as
  duas variantes acertam.
- **O custo** é ~5,6 mil tokens de entrada a mais por resposta e ~1 s.
- **Nenhum número inventado** e **nenhuma resposta vazia** em 40 respostas
  (80 chamadas ao Claude, contando o juiz).
- O coach desta rodada custou ~US$ 2,30, pela conta dos tokens não cacheados
  a US$ 4/M de entrada e US$ 20/M de saída.

### Rodada 3 (`20261124-195326`): ajustar cartões contra o eval

A rodada 2 mostrou uma falha nas duas variantes: o coach **elogiava a
velocidade que vem do chute**, e esse critério reprovou nas 4 tentativas. Dois
cartões ganharam o princípio que faltava:
- **antecipação:** não elogiar velocidade quando a antecipação é alta, e avisar
  que o tempo até o abate vai subir no começo;
- **reação:** separar a reação do tempo de movimento.

Só os dois casos rodaram de novo, 3 vezes cada:
- o critério passou em **6 de 6** (antes, 0 de 4);
- o mapa certo apareceu em 5 de 6 execuções. Na sexta, o coach não consultou
  os cartões e desconfiou dos dados, o que é o limite do sintético descrito
  abaixo.

### Limites e próximos alvos

- **n pequeno:** 2 execuções por caso. Diferenças de 0,1 a 0,2 na nota do juiz
  estão dentro do ruído. O que é robusto: o mapa certo (100% contra 89%) e o
  critério do chute (6/6 contra 0/4).
- **Chute sintético:** o `synth` não consegue plantar um chute que a medida
  veja saindo para o lado errado, porque o movimento contrário não conta como
  início rumo ao alvo. Por isso o chute "perfeito" ainda parece robótico às
  vezes.
- **Próximo alvo do playbook:** o juiz critica, em quase todos os casos,
  **números técnicos demais** no elogio (0,016°, eficiência 0,974). Uma regra
  como "cite só os números do foco, no máximo 3 ou 4" deve subir a clareza.
  Conferir com `--repeat 2`.
- **Casos que faltam:** conflito entre cartão e dado (o jogador já domina o
  cenário indicado), pergunta de equivalente no KovaaK's e montagem de rotina
  semanal.
