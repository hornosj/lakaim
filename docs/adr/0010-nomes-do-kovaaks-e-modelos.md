# 0010 — Nomes do KovaaK's no catálogo, Sonnet 5.5 no coach e mapas das playlists como conhecimento

Data: 2026-11-24 · Status: aceito

## Contexto

O dono pediu três coisas:

1. **Nomes:** os nomes próprios do catálogo ("Faísca", "Grade"…) não diziam
   nada a quem treina no KovaaK's. Ele quer os nomes exatos dos mapas e das
   categorias do KovaaK's.
2. **Modelos:** a análise deve rodar no **Sonnet 5.5**. O Opus ficaria só para
   gerar mapas, mas com um benchmark para decidir qual modelo fica nessa parte.
3. **Mapas:** extrair os mapas das playlists online dele, classificá-los num
   esquema novo do Lakaim e transformá-los em cartões do coach.

## Decisão

1. **Catálogo com os nomes e as categorias do benchmark Voltaic S5.**
   - Os nomes vieram da própria API do KovaaK's (`benchmarks/player-progress-rank-benchmark`, ids 432/431/427).
   - Cada família do Lakaim leva o nome exato de um cenário da sua categoria em
     cada nível: VT Pasu, VT 1w4ts/1w3ts/1w2ts, VT Frogtagon, VT PGT,
     VT Aether, VT Raw Control, VT DotTS, VT FlyTS e VT Penta Bounce.
   - As categorias são Dynamic, Static e Linear Clicking; Precise, Reactive e
     Control Tracking; Speed, Evasive e Stability Switching. Os níveis são
     Novice, Intermediate e Advanced.
   - **Os ids internos (`faisca-novato`…) não mudam:** sessões, régua e trilha
     guardam por eles.
   - A tela diz que os parâmetros são do motor do Lakaim e que o placar não se
     compara um a um com o do KovaaK's.
   - Duas referências antigas estavam erradas e foram corrigidas: o Evasive
     Switching é DriftTS/FlyTS (não AvasiveTS), e o Reactive Tracking é
     Aether/Ground.
2. **Sonnet 5.5 na análise e também na geração de mapas.**
   - A geração passou a ser um **agente gerador** separado
     (`agent.generate_map`), com o próprio prompt e só as ferramentas
     `get_duels` e `create_scenario`.
   - O coach de análise o chama pela ferramenta `generate_scenario`. O modelo de
     cada papel é configurável: `LAKAIM_MODEL` para a análise e
     `LAKAIM_GEN_MODEL` para a geração.
   - **O benchmark** (`evals/gen_bench.py`, 6 partidas sintéticas × 3) empatou
     os dois modelos na geração:
     - foco certo: 89% nos dois e, depois de corrigir um caso no limiar,
       100% nos dois;
     - explicação: 3,6–3,8 de 5 nos dois;
     - custo e tempo: o Sonnet saiu por US$ 0,013 e 5,7 s por mapa, contra
       US$ 0,031 e 8,6 s do Opus.
   - Com qualidade igual, **fica o Sonnet**.
3. **Mapas das playlists como conhecimento consultável.**
   - 749 mapas das 101 playlists inscritas, classificados por Sonnet 5.5 com
     saída estruturada num esquema de vocabulário fechado
     ([design-mapas-kovaaks](../design-mapas-kovaaks.md)).
   - Viram cartões `kind="mapa"` no `search_knowledge`. Ficam fora da busca
     padrão e entram por `kind="mapa"` ou `weakness`.

## Consequências e custos

- **A análise no Sonnet perde um pouco de qualidade.** Nos 10 casos × 2, com o
  mesmo juiz:
  - mapa certo: 94% contra 100%;
  - nota do mapa: 4,22 contra 4,39;
  - consultou o cartão certo: 55% contra 90%;
  - números inventados: zero nos dois.
- **E custa bem menos:** metade dos tokens de entrada, preço por token pela
  metade e 40% mais rápido.
- **O ponto fraco é o Sonnet consultar menos os cartões.** O prompt ganhou uma
  regra explícita ("SEMPRE consulte… com weakness=…"), medida em
  [design-modelos](../design-modelos.md).
- **O nome do KovaaK's num cenário do Lakaim pode sugerir equivalência de
  placar.** A tela e o prompt avisam que não há.
- **A classificação dos mapas é inferência,** a partir do nome, da descrição e
  das tags, não dos parâmetros do `.sce`. Cada mapa traz a `confidence`.
