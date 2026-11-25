# Decisões de arquitetura (ADRs)

Cada ADR registra uma decisão: o contexto, o que foi decidido, por que e o que
isso custa. Um ADR não se edita para mudar de ideia. Escreve-se outro que o
substitui e marca-se o antigo como "substituído por NNNN". O formato vem do
[aimscope](https://github.com/hornosj/aimscope/tree/main/docs/adr), de quem o
Lakaim é a evolução.

| # | Decisão | Status |
|---|---|---|
| [0001](0001-agente-no-sprite-machine-so-repassa.md) | O agente mora num Sprite; a Machine pública só serve o site e repassa | aceito |
| [0002](0002-coach-laco-de-ferramentas-proprio.md) | O coach é um laço de ferramentas próprio, e todo número vem de uma ferramenta | aceito |
| [0003](0003-medir-o-mecanismo-contra-o-alvo-real.md) | Medir o mecanismo do movimento contra o alvo real, no navegador | aceito |
| [0004](0004-partidas-gravadas-no-pc-comandadas-pelo-site.md) | Partidas de Valorant gravadas no PC, comandadas pelo site | aceito; falta calibrar com uma partida real |
| [0005](0005-cenarios-como-especificacao-parametrica.md) | Todo cenário é uma especificação paramétrica que o mesmo motor roda | aceito |
| [0006](0006-um-coach-por-jogador-num-sprite-so.md) | Um coach por jogador: código pessoal e pastas separadas num Sprite só | aceito |
| [0007](0007-regua-provisoria-e-gamificacao-derivada.md) | Régua provisória dos benches, Score único e gamificação derivada das sessões | aceito; régua provisória |
| [0008](0008-sala-tela-cheia-e-duas-teclas-por-acao.md) | Sala em volta dos alvos, tela cheia no clique que abre e duas teclas por ação | aceito; falta teste humano |
| [0009](0009-linguagem-destilada-no-prompt-conhecimento-por-ferramenta.md) | A linguagem do coach é destilada no prompt; o conhecimento de mapas vem por ferramenta | aceito; com evals |
| [0010](0010-nomes-do-kovaaks-e-modelos.md) | Nomes do KovaaK's no catálogo, Sonnet 5.5 no coach (análise e geração) e mapas das playlists como conhecimento | aceito |
| [0011](0011-mapas-do-kovaaks-jogaveis-por-aproximacao.md) | Os mapas do KovaaK's rodam no site por aproximação, e o coach cria variações como receita | aceito |
| [0012](0012-cache-movel-e-saidas-enxutas-no-coach.md) | Cache móvel no laço do coach, histórico do chat em janela estável e saídas de ferramenta enxutas | aceito; não publicado |

O estado atual do projeto e a linha do tempo estão em [../estado-atual.md](../estado-atual.md).
