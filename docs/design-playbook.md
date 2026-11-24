# Playbook do coach: como ele fala

Status: **no prompt** desde 24/11/2026 (`backend/lakaim/coach/playbook.py`),
provado com uma leitura real antes e depois. Publicado no Sprite `lakaim-joao` em 24/11/2026. Os cartões de conhecimento vieram depois: [design-conhecimento](design-conhecimento.md).

É o primeiro passo da etapa de "RAG" do coach. A decisão de separar a
linguagem (destilada no prompt) do conhecimento consultável (cartões de mapa,
mais adiante) está no [ADR 0009](adr/0009-linguagem-destilada-no-prompt-conhecimento-por-ferramenta.md).

## O que o playbook diz

`prompts.SYSTEM` é a soma de dois textos: as regras e as medidas, mais o
playbook no fim. O playbook tem 11 princípios, a ponte de vocabulário e as dicas
de mão.

Os 11 princípios:

1. Um foco principal e, no máximo, um segundo.
2. A dica aponta para o efeito na mira e no alvo, não para o músculo. Postura e
   tensão são a exceção.
3. Começar pelo que funciona, com o número. Nada de elogio vazio.
4. Criticar o movimento, nunca a pessoa.
5. Uma sessão não é tendência. Um platô é uma habilidade fraca puxando o resto.
6. Dificuldade no ponto certo, perto de 70% de acerto. A avaliação é a prova; o
   treino é outra coisa.
7. O jogador escolhe. No chat, faltando contexto, uma pergunta curta.
8. Toda prescrição diz qual medida deve se mover. Sem prometer prazo.
9. Descanso faz parte. Dor é motivo para parar, e o coach não diagnostica.
10. Não trocar a sens por uma sessão ruim.
11. O tom: português de quem joga, direto, sem bajulação nem emoji.

A **ponte de vocabulário** liga o termo da comunidade à medida do Lakaim:

| Termo da comunidade | Medida do Lakaim |
|---|---|
| overflick | overshoot |
| micro-ajustes | correções |
| chutar | antecipação |
| crosshair placement | `head_offset_pitch` |

As **dicas de mão** dão uma dica por fraqueza, sempre voltada ao efeito do
movimento.

Os exemplos têm uma leitura ruim, uma leitura boa e uma resposta a um jogador
frustrado. Os números deles estão marcados como **fictícios**, e a regra 1
("todo número vem de uma ferramenta") continua valendo.

## Fontes da curadoria

O que entrou é o ponto em que as fontes concordam, reescrito. Nenhum texto foi
copiado.

- **Aprendizagem motora**
  - Wulf e colegas sobre o foco externo da atenção e a frequência do feedback
    ([Frontiers in Psychology, 2010](https://www.frontiersin.org/articles/10.3389/fpsyg.2010.00190/full);
    [Shea e Wulf, 1999](https://gwulf.faculty.unlv.edu/wp-content/uploads/2014/05/Shea-and-Wulf-HMS-1999.pdf);
    [revisão no PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC3153799)).
    Esta é a base dos princípios 2 e 8.
  - O challenge point (Guadagnoli e Lee, 2004, *Journal of Motor Behavior*
    36(2)) é a base do princípio 6, que se alinha à escada de ~70% do
    adaptativo.
  - O desempenho na prática não é o mesmo que o aprendizado; vem da mesma
    literatura e é a base do princípio 5.
- **Feedback de treinador**
  - [Instrutores de tiro](https://www.police1.com/police-products/training-products/articles/how-to-give-your-trainees-feedback-that-matters-vZL9PqjF0BgUBsIG):
    poucos pontos por sessão, atenção na habilidade e não na pessoa.
  - [Resumo do Hattie (FIFA)](https://www.fifatrainingcentre.com/en/environment/science-explained/high-performance/train/john-hattie-feedback.php):
    muito feedback e pouca retenção.
  - [Scottish Athletics](https://www.scottishathletics.org.uk/wp-content/uploads/2014/04/intervention_strategies.pdf):
    perguntas que fazem o atleta analisar o próprio desempenho.
  - Estas fontes são a base dos princípios 1, 4 e 7.
- **Aim training**
  - Os artigos do Aimlabs sobre
    [platô](https://aimlabs.com/articles/aimlabs/when-your-aim-training-hits-a-plateau/)
    e [descanso](https://aimlabs.com/articles/aimlabs/rest-is-part-of-the-aim-training-routine/).
  - Os documentos da Voltaic:
    - [benchmarks](https://docs.google.com/document/d/1vHiQRZMBJlmI69-SgHm3i0eS5ALfq2hEu-ZPyvC6ycE/mobilebasic);
    - [rotinas fundamentais](https://docs.google.com/document/d/1BPiDxbaqQVxInKwFfdr_AJdJDYVGKbUBGHJDKOeUy-Q/mobilebasic);
    - [VDIM](https://docs.google.com/document/u/0/d/1vtimJhaK-SEPdThND85qAfotWKp66RyJa9MJ8XiPEyw/mobilebasic),
      que é feito pela comunidade e não é oficial.
  - Destas fontes vieram três ideias: o benchmark é a prova e não o treino; um
    platô é uma habilidade fraca; descansar faz parte do treino. Elas são a base
    dos princípios 5, 6 e 9.
- **Ficaram de fora** os blogs com prazo prometido ("30 dias e você sobe") e o
  conselho de trocar de sens a cada platô. O primeiro é folclore; o segundo
  virou o princípio 10, que diz o contrário.

## Prova: leitura real antes e depois (24/11/2026)

**Como foi feito**
- Script em scratchpad, com o mesmo modelo, a mesma sessão real do dono
  (`20261124-153201-1e8b58`, Flick v1, 82 alvos) e uma cópia dos dados.
- O prompt antigo veio do `HEAD` e o novo tem o playbook.

**Leitura da sessão**
- As duas versões acharam o mesmo problema: antecipação de 69%. A versão nova:
  - abriu pelo que funciona (483 ms, 121,5 abates/min);
  - deixou um foco principal e marcou o segundo como **"Depois"**, em vez de uma
    lista de dois itens iguais;
  - usou as dicas de mão do playbook ("a reação honesta fica mais rápida, o
    chute não"; "pouse a mira como se ele fosse frágil").
- O playbook (~6,5 mil caracteres) entra no prefixo cacheado. O
  `input_tokens` relatado (14,1 mil antes, 14,4 mil depois) não conta a parte
  lida do cache, então não serve para medir esse custo.

**Chat** ("tô treinando faz uns dias e não saio do lugar, será que é a sens?")
- Nas 3 repetições, o coach mostrou com os números onde está a evolução e
  descartou a sens com a medida (acerto de 94%, overshoot de 0,72°).
- Numa quarta tentativa, a resposta veio **vazia**. Isso não se repetiu, mas
  expôs um ponto fraco do laço: se o modelo escreve a resposta junto da última
  ferramenta, a última ida volta sem texto.
- Corrigido em `agent.py`: o laço guarda o último texto escrito e nunca devolve
  resposta em branco. O caso tem teste.
- **Atualização (eval de fumaça, mesmo dia):** a causa real é outra. No Opus
  5.5, o texto escrito *entre* ferramentas volta como bloco de thinking, vazio
  por padrão. O coach redigia a leitura, chamava `remember`, e a leitura sumia.
  A correção tem duas partes:
  - a regra 6 do prompt pede todas as ferramentas antes da resposta;
  - o laço pede a resposta final uma vez (`agent.ASK_FINAL`), só acrescentando
    ao histórico.

  Ver [design-evals](design-evals.md).

## Próximos passos

1. **Cartões de cenário e a ferramenta `search_knowledge`.** É o conhecimento
   consultável: o mapa certo para cada fraqueza, com fonte e data.
2. **Evals com os jogadores simulados.** O juiz usa uma rubrica:
   - recomendou o mapa certo;
   - foi claro;
   - teve o tom deste playbook;
   - não inventou número.
3. **Busca híbrida**, só se os evals mostrarem que a busca textual não basta.
