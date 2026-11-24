# Cenários adaptativos e o harness que os prova

Status: **fase 1 feita** (24/11/2026), na **Faísca** (clicking dinâmico). As
fases 2 a 5 continuam propostas.

## Fase 1: o que existe e o que foi provado

- `web/src/trainer/staircase.ts` e o espelho `backend/lakaim/staircase.py`: a
  escada 2-para-cima/1-para-baixo, com passo de ×1,15 que cai para ×1,06 depois
  de 4 inversões. O equilíbrio é a média geométrica das últimas inversões
  (até 8), descartando as 2 primeiras; precisa de pelo menos 6 inversões.
- A Faísca adaptativa (`faisca-adaptativo`) adapta a velocidade do strafe
  (de 8 a 140°/s, partindo de 36). Cada alvo é um teste: sucesso = abatido sem
  tiro errado e em até 2 s. O alvo que passa de 2 s some e conta como fracasso.
- A sessão leva o traço `adaptive_trace` (`[t, valor, 1|0]` por teste). A
  análise refaz a escada a partir dos resultados e **confere se os valores
  batem** com os gravados (`replay_ok`). O resultado é o **equilíbrio**.
- **Harness** (`npm run harness` em `web/`): 4 jogadores simulados (iniciante,
  médio, bom, elite), com reação, atraso de percepção, ganho, ruído de mira e
  tolerância de clique, jogam com o motor real e semente fixa
  (determinístico). Resultado em 6 sementes cada:

  | jogador | equilíbrio (mediana) | faixa | sucesso após assentar |
  |---|---|---|---|
  | iniciante | 16,5°/s | 10,2–18,1 | 67% |
  | médio | 24,4°/s | 22,0–25,9 | 69% |
  | bom | 33,7°/s | 30,7–36,3 | 70% |
  | elite | 47,5°/s | 46,9–50,4 | 73% |

  > **Números do modelo antigo dos simulados.** Em 24/11 os simulados ganharam
  > predição da velocidade do alvo e tremor de mão, para a régua da gamificação
  > ([ADR 0007](adr/0007-regua-provisoria-e-gamificacao-derivada.md)). Com
  > eles, os equilíbrios (medianas de 6 sementes) passaram a ser:
  > - iniciante 12,7°/s (8,4–20,8);
  > - médio 15,5°/s (13,6–22,2);
  > - bom 54,3°/s (39,6–61,3);
  > - elite 106,2°/s (71,5–123,7).
  >
  > Bom e elite seguem separados, mas **iniciante e médio se sobrepõem**. A
  > fixture do teste (`tests/fixtures/faisca_harness.json`) continua sendo a do
  > modelo antigo e prova a paridade da escada TS × Python, que não mudou.

  Os grupos não se sobrepõem, o sucesso fica perto dos 70,7% da teoria, e a
  escada do Python refaz as 24 do navegador **teste a teste** (0 divergências).
  Isso virou regressão: `tests/test_harness_parity.py` lê o fixture
  `tests/fixtures/faisca_harness.json`, gerado pelo harness.
- Um observador psicométrico simulado (`tests/test_staircase.py`) prova que a
  escada acha o ponto de 70,7% com erro mediano abaixo de 12%.
- O coach (`prompts.py`) sabe que o resultado do adaptativo é o equilíbrio, não
  o acerto. Testado com o Claude de verdade: comparou duas sessões pela
  variação do equilíbrio e mandou conferir na régua fixa.

Decisões tomadas com o padrão (dá para mudar): alvo de 70,7%, a velocidade
aparece no HUD, e o parâmetro é a velocidade do strafe.

---

## O problema

Um cenário fixo só fica no ponto certo de dificuldade para um jogador e por
pouco tempo. Fácil demais não ensina nada, e difícil demais só gera frustração
e ruído. A literatura de aprendizagem motora chama isso de *challenge point*
(Guadagnoli & Lee, 2004). A ideia do Lakaim é manter o jogador **perto do
limite dele, numa habilidade de cada vez**, e deixar o coach decidir **qual**
habilidade atacar.

Daí saem duas camadas, com escalas de tempo diferentes:

| Camada | Escala | Quem decide | O que muda |
|---|---|---|---|
| **Controlador** | dentro da sessão, a cada alvo ou janela | regra determinística | um ou dois parâmetros da `ScenarioSpec` (raio, velocidade, vida, frequência de mudança de direção) |
| **Planejador** | entre sessões | o coach (o LLM decide a intenção) + regras (a dose) | qual família, ponto de partida, qual parâmetro adaptar e o alvo de desempenho |

E um **harness** que prova as duas camadas **antes** de chegarem a um humano:
jogadores simulados, rodadas em lote, métricas de convergência e testes de
regressão.

## Regra de ouro: medir com fixo, treinar com adaptativo

Num cenário adaptativo, a dificuldade muda no meio da sessão. Comparar o
acerto de hoje com o de ontem deixa de fazer sentido: o placar fica parado em
~75% de propósito. Por isso:

- **Os cenários fixos do catálogo continuam sendo a régua** (a equivalência com
  a Voltaic, o histórico, o coach comparando sessões).
- **No adaptativo, o resultado é o PONTO DE EQUILÍBRIO**: o raio, a velocidade
  ou a vida em que o jogador estabiliza. "Seu raio de equilíbrio no Fio caiu de
  0,82° para 0,71° em uma semana" é uma medida de progresso melhor que o placar.
- A análise passa a receber o **traço da dificuldade** (o parâmetro ao longo do
  tempo) e condiciona as medidas a ele.

## 1. A especificação vira contínua

Hoje a `ScenarioSpec` tem três níveis fixos por família. O controlador precisa
de **um eixo de dificuldade por parâmetro**, com limites e passo:

```ts
interface Knob {
  param: "radiusDeg" | "motion.speed" | "hpMs" | "motion.minMs" | "targets";
  min: number; max: number;
  step: number;          // multiplicativo: 0,9 = 10% mais difícil
  harderIs: "down" | "up"; // raio menor é mais difícil; velocidade maior é mais difícil
}
```

Os três níveis de hoje viram **pontos de partida** nesse eixo. O Novato,
Intermediário e Avançado continuam existindo para a régua fixa.

## 2. O controlador (dentro da sessão)

Para começar, uma **escada** (*staircase*) clássica da psicofísica:

- **Clicking**: cada alvo é um teste. Acertou → sucesso. Duas vitórias
  seguidas deixam mais difícil, e uma derrota deixa mais fácil (regra
  2-para-cima, 1-para-baixo). Essa escada converge para **~70,7% de sucesso**
  (Levitt, 1971). "Sucesso" pode ser "matou em menos de X ms", e não só "acertou".
- **Tracking**: a janela é de 2 s. Sucesso = tempo na mira ≥ 75% na janela.
- **Switching**: cada abate é um teste. Sucesso = tempo até o abate abaixo da
  mediana móvel.

Regras de segurança:

- Passo multiplicativo, com o passo caindo depois de 4 inversões (converge sem
  oscilar).
- Só um parâmetro por vez. Mexer em raio e velocidade juntos confunde a medida.
- Limites duros por família, para o cenário nunca virar outro.
- Tudo determinístico e gravado: cada mudança entra na sessão como
  `[t_ms, param, valor]`.

Depois da escada, se o harness mostrar ganho, dá para trocar por um estimador
bayesiano (QUEST/PEST), que converge em menos testes.

## 3. O planejador (entre sessões)

O coach já tem a memória e o histórico. Ele ganha uma ferramenta nova:

```
propose_program(family, start_tier, knob, target_success, why)
```

O planejador também segue regras:

- O LLM escolhe **o que atacar** (ex.: "antecipação alta → Faísca adaptando a
  frequência de strafe"), dentro de um conjunto fechado de combinações válidas
  família × parâmetro.
- As regras escolhem **a dose**: o ponto de partida sai do último equilíbrio
  daquela combinação (ou do nível fixo, se não houver), e o alvo de sucesso
  fica entre 65% e 80%.
- Toda proposta vira uma **previsão** ("o equilíbrio do raio deve cair 5% em 3
  sessões") que o coach confere depois. É o loop previsto × realizado que já
  existia no aimscope.

## 4. O harness

O harness é o que deixa mexer no controlador sem testar em gente. A semente já
existe: o `web/scripts/bot.ts` joga os 27 cenários com o motor real do
navegador e gera sessões no formato real (foi assim que achamos o bug das
inversões).

Peças:

1. **Jogadores simulados com parâmetros humanos**: tempo de reação, atraso de
   perseguição, ganho (a agressividade da correção), ruído motor proporcional
   à velocidade (lei de Fitts e Schmidt), overshoot e taxa de antecipação.
   Um "jogador" é um vetor desses números.
2. **Calibração pelos dados reais**: ajustar esses parâmetros às sessões de
   verdade do jogador (a reação de 150 ms, os 69% de antecipação, o overshoot
   de 0,72°). Assim o harness simula o jogador **dele**, não um robô genérico.
3. **Corredor em lote**: N jogadores × M controladores × K sementes →
   sessões → a mesma análise Python de produção.
4. **Métricas do controlador**:
   - **Convergência**: em quantos testes o parâmetro entra na faixa de ±10% do
     equilíbrio verdadeiro (que no jogador simulado é conhecido).
   - **Estabilidade**: oscilação depois de convergir.
   - **Taxa de sucesso alcançada**: o alvo é 70,7%; a medida tem que bater.
   - **Viés**: o equilíbrio estimado contra o verdadeiro.
5. **Testes de regressão** (pytest e node): "a escada converge em < 30 alvos
   para o jogador médio", "nunca sai dos limites", "o traço gravado reproduz a
   sessão".
6. **Avaliação do planejador** (o LLM): cenários de histórico sintético com uma
   fraqueza plantada (ex.: atraso de realinhamento alto) e a checagem de que a
   proposta ataca essa fraqueza, num conjunto fixo de casos. É um *eval* do
   coach, rodado à parte, porque custa créditos.

O harness roda **no Sprite**, que é o computador do agente. O coach pode usar
o harness como ferramenta ("simule este programa no jogador calibrado antes de
me propor") e só propor o que passou.

## Fases

1. **Escada no motor + traço gravado + análise do equilíbrio** (front e Python).
   Testada no robô.
2. **Jogadores simulados parametrizados + corredor em lote + métricas** (node e
   Python). Testes de convergência.
3. **Calibração pelos dados reais** do jogador.
4. **`propose_program` no coach + previsto × realizado.**
5. **Eval do planejador** e o harness como ferramenta do coach no Sprite.

## Decisões em aberto (do João)

- **Alvo de sucesso**: 70,7% (a escada clássica) ou um valor por categoria
  (tracking costuma ser treinado em 75 a 80%)?
- **O adaptativo aparece para o jogador?** Mostrar o parâmetro mudando ("raio
  0,84° ↓") ajuda a entender, mas pode virar distração.
- **Por onde começar**: tracking (Fio, adaptando o raio) é o caso mais limpo de
  medir; clicking (Faísca, adaptando a velocidade) é o que mais conversa com a
  antecipação que apareceu nos seus dados.
