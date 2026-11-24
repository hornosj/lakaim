# Gamificação: avaliação, trilha e hábito

Referência: o Duolingo. Primeiro uma avaliação que diz onde o jogador está,
depois uma trilha que ele escolhe livremente, e o hábito diário (ofensiva,
meta, missões, liga). O que muda em relação ao Duolingo é que o progresso é
MEDIDO: a energia de cada habilidade sai das sessões, não de lições
cumpridas.

## Energia, Score e estrela

- 9 habilidades = as 9 famílias do catálogo (as subcategorias da Voltaic S5.5).
- Energia de 100 a 1200, na escala dos ranks da Voltaic (Ferro 100 … Celeste 1200).
- Energia da família = média das 3 últimas medidas (`backend/lakaim/game.py`).
- **Lakaim Score** = média harmônica das 9 energias (como o rank geral da
  Voltaic): uma habilidade fraca puxa o total. Na tela: o número e a estrela
  (radar das 9), com a avaliação tracejada por baixo (antes × agora).

## A régua (`backend/lakaim/ruler.py`, `ruler_v1.json`)

**Provisória.** Ainda não há população de jogadores. Os 4 jogadores simulados
do harness (`web/scripts/harness.ts`) jogaram as 9 famílias × 3 níveis × 2
sementes (216 sessões), e cada um foi ancorado num rank da Voltaic:
iniciante 250, médio 450, bom 650, elite 900. A medida principal (abates/min
no clicking e switching, tempo na mira no tracking) vira a curva medida →
energia por família × nível.

    cd web && npx esbuild scripts/harness.ts --bundle --platform=node --format=esm --outfile=../sprite/.build/harness.mjs
    node ../sprite/.build/harness.mjs --ruler ../sprite/.build/ruler
    cd ../backend && .venv/Scripts/python -m lakaim.ruler build ../sprite/.build/ruler

Para os simulados conseguirem seguir alvos em movimento, eles ganharam
predição (fração da velocidade do alvo que antecipam) e tremor de mão (ruído
de velocidade proporcional ao `noiseDeg`). Algumas curvas de tracking ainda têm
degraus entre médio e bom: é o limite de 4 pontos por curva.

**Âncora real** (`backend/lakaim/bench.py`): quem liga a conta da Steam traz a
energia oficial nos benchmarks da Voltaic S5 (KovaaK's, ids 432/431/427). A
energia de cada cenário do bench segue a planilha: cada limiar vale a energia
do rank, com interpolação linear entre eles. A família vale o melhor cenário
da subcategoria, e a melhor entre os 3 benches. O deslocamento por família é
`bench − Lakaim` na hora da ligação, limitado a ±300, e somado às medidas
seguintes.

## Fluxo

1. **Avaliação**: 9 cenários de 40 s (intermediário), um por habilidade, em
   sequência. Pode parar e continuar depois. No fim vem a revelação: o Score
   subindo, o rank, a estrela e a sugestão do coach.
2. **Trilha**: as 9 unidades, na ordem sugerida (da mais fraca para a mais
   forte). O coach diz que essa ordem tende a render mais e que a escolha é
   do jogador.
   - **Lição** é o nível recomendado pela energia: < 400 novato, < 700 intermediário, senão avançado.
   - 3 lições liberam a **prova**: o intermediário fixo, que atualiza a energia.
   - A prova coroa (★) se mantiver ou subir a energia.
3. **Hábito**:
   - XP: 10 por minuto, +5 por recorde pessoal, +5 por lição, +15 por prova, +10 por cenário da avaliação. Depois de 45 min no dia, metade.
   - Meta diária de 10, 20 ou 30 min.
   - Ofensiva: um dia de folga por semana não quebra.
   - Fôlego: cai quando a última medida do dia fica muito abaixo da melhor do dia, ou depois de 45 min.
   - 3 missões por dia, sorteadas pela data.
4. **Liga dos amigos**: todos os jogadores do Sprite, ordenados pela EVOLUÇÃO
   do Score na semana (%), não pelo Score. Quem começou agora compete de igual.
5. **Mapas gerados**: estrelas pelo raio de equilíbrio frente à cabeça real
   (≤2× ★, ≤1,5× ★★, ≤1× ★★★). "Transferiu" é a conquista em que a partida
   gravada seguinte mostra o duelo melhor (chegada ≥5% mais rápida ou
   overshoot ≥10% menor).

Tudo é derivado das sessões salvas (nada de contador que desanda). O único
estado próprio é `progress.json` na pasta do jogador, com a meta diária e a
âncora do bench. O coach lê tudo pela ferramenta `get_progress`.

## Rotas

| Rota | O que faz |
|---|---|
| `GET /api/progress` | Score, energias, avaliação, XP, ofensiva, fôlego, missões, conquistas, coleção, semana |
| `GET /api/trail` | as unidades e a ordem sugerida |
| `GET /api/league` | a liga da semana; só sai nome, %, Score e XP |
| `POST /api/progress/goal` | define a meta diária |
| `POST /api/bench` | liga a conta do KovaaK's |
| `POST /api/bench/unlink` | desliga a conta do KovaaK's |
| `POST /api/sessions` | aceita `context.kind` (`placement`, `lesson`, `prova` ou `livre`) e devolve `rewards` |

`/#revelacao` reabre a tela de revelação.
