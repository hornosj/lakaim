# Conhecimento do coach: cartões e `search_knowledge`

Status: **no código** desde 24/11/2026, provado com uma leitura real antes e
depois. Publicado no Sprite `lakaim-joao` em 24/11/2026.

É o passo 2 da etapa de "RAG" ([ADR 0009](adr/0009-linguagem-destilada-no-prompt-conhecimento-por-ferramenta.md)).
O passo 1, o playbook de linguagem, está em [design-playbook](design-playbook.md).

## A divisão de papéis

| Quem | Diz o quê | De onde vem |
|---|---|---|
| Números do jogador | **o que** está errado | as ferramentas de medida (ADR 0002) |
| Cartões | **como** treinar: cenário, dica de mão, medida a conferir, condução do treino | `search_knowledge` |
| Agente | junta os dois e mostra os dois | o prompt (`prompts.py`, "Dado e conhecimento") |

Quando os dois discordam, no diagnóstico vale o número e no método vale o
cartão, ajustado ao jogador. O nível do cenário sai da trilha ou do histórico,
não do cartão.

## Os cartões (`backend/lakaim/coach/cards.json`)

São 37 cartões, de três tipos:

- **13 cartões `cenario`:**
  - as 9 famílias do catálogo, com os equivalentes no KovaaK's;
  - o Flick e o Tracking de diagnóstico;
  - a Faísca adaptativa;
  - os cenários gerados das partidas.
- **15 cartões `fraqueza`:**
  - o sinal nas medidas;
  - a causa provável;
  - a dica de mão, voltada ao efeito;
  - `recommend`: os cenários, cada um com o porquê;
  - `check`: a medida que deve se mover.
- **9 cartões `metodo`:** subir ou descer de nível, ponto de desafio, prova não
  é treino, platô, descanso e dor, sessão do dia, variedade, sensibilidade e
  transferência para o jogo.

Cada cartão tem `id`, `kind`, `title`, `families`, `measures`, `tags`, `body`,
`sources` (chaves do registro `sources` no topo do arquivo), `confidence`
(`alta`, `media` ou `baixa`) e `updated`. Os de cenário têm também `progress` e
`kovaaks`; os de fraqueza, `recommend` e `check`.

**Regras de conteúdo:**
- O cartão descreve o comportamento do cenário, não os parâmetros exatos (raio,
  velocidade). Assim ele não fica velho quando o catálogo muda.
- `tags` leva os termos da comunidade (overflick, micro-ajuste, crosshair
  placement), para a busca casar com o jeito de falar do jogador.
- Os limiares citados (reação de 200–250 ms normal, direção abaixo de 10°,
  realinhamento perdido acima de 350 ms) são os mesmos do prompt. Os cartões
  não criam limiar novo.
- O texto é reescrito das fontes, nunca copiado.

### Como adicionar um cartão
1. Acrescente o cartão em `cards.json`. Se a fonte for nova, registre-a em
   `sources`.
2. Rode `backend/.venv/Scripts/python -m pytest -q tests/test_knowledge.py`.
   Os testes conferem:
   - os ids são únicos;
   - toda fonte existe no registro;
   - as famílias e os cenários de `recommend` existem;
   - toda medida citada existe em alguma análise.
3. Se o cartão responde a uma pergunta típica, acrescente o par (pergunta,
   cartão esperado) em `test_search_puts_the_right_card_first`.

## A busca (`backend/lakaim/coach/knowledge.py`)

O corpus é pequeno, então a busca é **BM25 em memória** e não usa vetor:

- **Normalização:** acentos dobrados ("Relâmpago" = "relampago"), `_` vira
  espaço e há uma lista curta de stopwords.
- **Radical:** os 6 primeiros caracteres de cada palavra; "correção" e
  "correções" viram "correc".
- **Peso dos campos:** título, tags e medidas valem 3; famílias e equivalentes
  do KovaaK's, 2; o texto, 1.
- **Medida pelo nome exato** (ex.: `reversal_lag_ms`) ganha um empurrão.
- **Filtros:** `kind`, `family` e `measure`. Sem pergunta, só com filtro, as
  fraquezas vêm primeiro.
- **Retorno:** até 6 cartões, com as fontes resolvidas para título e link. Sem
  casamento, volta uma lista vazia e uma nota.

O teste fixo tem 14 perguntas, do jeito que o jogador fala ("overflick nos
alvos longos", "tô estagnado", "minha sens tá errada?", "equivalente do PGT").
Todas põem o cartão certo em primeiro. A busca híbrida só entra se os evals
mostrarem que isso não basta.

## Prova: leitura real antes e depois (24/11/2026)

**Como foi feito**
- Mesmo modelo, a sessão real do dono `20261124-153201-1e8b58` e uma cópia dos
  dados.
- "Antes" é o `HEAD` `e5a265f` (com playbook e sem a ferramenta); "depois" tem
  os cartões.

**Leitura da sessão**
- A versão nova consultou `search_knowledge` e `get_progress`.
- O cartão de antecipação indica a Grade, mas o jogador já está em Celeste
  nela. O coach disse isso e trocou pela Faísca novato, a primeira da trilha e
  ainda pendente na avaliação: é a regra "no método vale o cartão, ajustado ao
  jogador".
- A versão antiga prescreveu a Grade sem olhar a energia.
- A nova também repetiu o aviso do cartão: "é normal a reação subir um pouco no
  começo".

**Chat** ("que mapa eu jogo pra melhorar meu tracking? sinto que fico tremendo")
- As duas versões indicaram o Fio novato.
- A nova seguiu o cartão de suavidade: primeiro a dica de corpo ("solte a
  pegada, ombro relaxado"), depois o foco no efeito ("movimento contínuo").
- As medidas a conferir também vieram do cartão: erro médio cai, tempo na mira
  sobe.

## Próximos passos

1. **Evals:**
   - Os jogadores simulados do harness viram perfis com fraqueza conhecida.
   - Cada caso diz o cartão e o cenário esperados.
   - Um juiz com rubrica avalia o mapa certo, a clareza, o tom do playbook e a
     ausência de número inventado.
2. **Ampliar a curadoria:** mais fontes de coaches e equivalentes do KovaaK's
   por nível. Cada fonte nova entra com data e confiança.
3. **Busca híbrida**, só se os evals pedirem.
