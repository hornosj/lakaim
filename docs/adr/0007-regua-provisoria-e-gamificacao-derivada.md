# 0007 — Régua provisória dos benches, Score único e gamificação derivada das sessões

Data: 2026-11-24 · Status: aceito (régua provisória até haver jogadores)

## Contexto

O feedback de um usuário foi que faltava ponto de partida e sensação de
progresso. O pedido do dono: uma **avaliação** que define os próximos passos e
uma gamificação que mostre quanto a mira melhorou, com o Duolingo como
referência.

O problema de fundo é que **não há população de jogadores** para calibrar o que
é "bom". O [ADR 0004 do aimscope](https://github.com/hornosj/aimscope/blob/main/docs/adr/0004-regua-absoluta-para-skills-score-driven.md)
já tinha mostrado o erro de misturar régua relativa com régua absoluta.

## Decisão (escolhas do usuário marcadas com ★)

1. **★ Um Score só**: a média harmônica das energias das 9 habilidades, mostrada
   como **número e estrela** (radar).
   - A energia vai de 100 a 1200, na escala dos ranks da Voltaic (Ferro a Celeste).
   - A média é harmônica, como o rank geral da Voltaic: uma habilidade fraca
     puxa o total para baixo.
2. **★ A régua provisória se baseia nos benches**, já que não há jogadores
   (`backend/lakaim/ruler.py`, `ruler_v1.json`).
   - Os 4 jogadores simulados do harness são ancorados em ranks da Voltaic:
     iniciante 250, médio 450, bom 650, elite 900.
   - A medida principal de cada família × nível vira uma curva medida → energia.
   - **Âncora real** (`bench.py`): quem liga a Steam traz a energia oficial nos
     benchmarks Voltaic S5 do KovaaK's. A energia de cada cenário segue a
     planilha (limiar = energia do rank, com interpolação linear).
   - O deslocamento por família é de ±300 no máximo.
3. **A avaliação vem primeiro**: 9 cenários de 40 s, um por habilidade. Antes
   dela não há Score.
4. **★ A trilha é sugerida, nunca imposta.**
   - O coach sugere começar pela habilidade mais fraca e diz que essa ordem tende a render mais.
   - O jogador escolhe livremente.
   - 3 lições liberam a prova (o nível intermediário fixo), e a prova coroa.
5. **★ A liga dos amigos é pela evolução** do Score na semana (%), não pelo Score.
6. **Tudo é derivado das sessões salvas** (`backend/lakaim/game.py`):
   - XP, ofensiva com um dia de folga por semana, meta diária e fôlego do dia;
   - missões, conquistas e estrelas dos mapas gerados.
   - O único estado próprio é o `progress.json`, com a meta e a âncora do bench.

## Justificativa

- Uma régua absoluta e provisória, **dita como provisória** na tela e no prompt
  do coach, é melhor que uma régua relativa ao próprio jogador, que mente sobre
  o nível. E melhor que nenhuma régua, que tira a sensação de progresso.
- Liga por evolução faz quem começou agora competir de igual com quem já mira bem.
- Derivar tudo das sessões evita contador que desanda: mudar a régua recalcula
  todo o histórico.

## Consequências

- Para seguir alvos em movimento, os simulados precisaram de predição e de
  tremor de mão. Com isso:
  - algumas curvas de tracking ainda têm degrau entre médio e bom;
  - na Faísca adaptativa, iniciante e médio passaram a se sobrepor (ver
    [design-adaptativo](../design-adaptativo.md)).
- **Recalibrar a régua quando houver jogadores reais.** A curva de cada
  família × nível é uma lista de pontos `[medida, energia]` em `ruler_v1.json`;
  dá para trocar os simulados por percentis de jogadores reais sem mexer no
  resto.
- A avaliação com o mouse travado ainda não foi jogada por uma pessoa.
