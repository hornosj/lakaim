# 0012 — Cache móvel no laço do coach, histórico do chat em janela estável e saídas de ferramenta enxutas

Data: 2026-11-25 · Status: aceito

## Contexto

O dono achou o consumo de tokens do coach exagerado. A medição
([design-custo](../design-custo.md)) mostrou que o system já era cacheado, mas:

- o **histórico do laço** (a mensagem inicial, as chamadas e os resultados de
  ferramenta) ia a preço cheio de novo em cada ida, e era o maior gasto de uma
  leitura com o cache quente (~57%);
- as **saídas de ferramenta** traziam campos que o coach não usa (os de busca
  nos cartões de mapa, p25/p75/média por faixa de distância, o nome dos campos
  repetido em cada duelo);
- o **chat** reconstruía a janela das 12 últimas mensagens andando de uma em
  uma, e nada se reaproveitava entre pedidos.

O gateway do Sprite só repassa a Messages API, sem beta. Tudo aqui usa só
`cache_control` nos blocos, que é da API padrão.

## Decisão

1. **Breakpoint móvel** em cada ida do laço (`agent._with_tail_cache`): o
   `cache_control` vai no último bloco da última mensagem, numa **cópia** da
   lista. O marcador não fica no histórico. Fica o breakpoint do system (que
   cobre as ferramentas, renderizadas antes dele).
2. **Janela do chat que anda de 4 em 4** (`agent._history_start`), com 9 a 12
   mensagens e breakpoint no fim do histórico. O pedido seguinte da conversa lê
   esse trecho do cache.
3. **Saídas enxutas:**
   - `get_session`: medianas e n por faixa de distância; o resumo sem a média.
   - `search_knowledge`: sem os campos que só servem à busca; a fonte dos mapas
     vai uma vez na nota.
   - `get_duels`: em colunas.
4. **Leitura pronta não se refaz:** o `POST` da leitura devolve a gravada.
5. **Medição permanente:** os quatro campos de `usage`, o custo em US$ e o
   `usage` de cada ida, no log do servidor e nos evals.
6. **TTL de 1 hora como opção** (`LAKAIM_CACHE_TTL=1h`). O padrão continua
   com 5 min até haver dados de uso real.
7. **Esforço por tipo de pedido como opção** (`LAKAIM_CHAT_EFFORT`). O padrão
   continua `medium` nos dois tipos (ver a seção Esforço do design).

## Justificativa

- **Breakpoint móvel em vez do cache automático (`cache_control` no topo do
  pedido):** o explícito funciona em qualquer caminho que repasse a Messages
  API. Ele também deixa o breakpoint do system como ponto de leitura garantido
  para todos os jogadores, porque o prefixo não tem dado do jogador.
- **Cópia, e não marcador no histórico:** marcadores acumulados passariam do
  limite de 4 depois de poucas idas.
- **Janela em degraus, e não histórico menor:** o coach continua vendo até 12
  mensagens, e o começo do histórico fica igual por 2 trocas seguidas.
- **Saídas enxutas só no que o coach não usava:** os números que o prompt manda
  citar (medianas, taxas, p25/p75 do resumo) continuam. Os evals conferem mapa
  certo, cartão certo e zero número sem origem.

## Consequências

- Com o cache quente:
  - leitura: US$ 0,0257 → US$ 0,0184 (−28%);
  - primeira mensagem do chat: US$ 0,0204 → US$ 0,0180 (−12%);
  - chat numa conversa de 12 mensagens: −29%;
  - mapa gerado: US$ 0,0138 → US$ 0,0091 (−34%).

  A qualidade ficou igual: mapa certo 100%, cartão certo 90%, zero número sem
  origem, critérios 100% e a nota do mapa de 4,22 para 4,47. A tabela está em
  [design-custo](../design-custo.md).
- O esforço `low` no chat corta 22% da saída, mas ainda não está provado sem
  perda. Fica como opção (`LAKAIM_CHAT_EFFORT`), desligada.
- A última ida de cada pedido grava no cache um trecho que ninguém lê
  (+25% sobre ele). Isso é menor que o que se ganha nas idas do meio.
- Um pedido frio (> 5 min sem uso) ainda paga ~US$ 0,027 para gravar o prefixo
  de 11,2 mil tokens. Os próximos passos são o TTL de 1 hora, se o uso real
  tiver intervalos de 5 a 60 min, e encolher o system quando houver evals para
  os fluxos de adaptativo e de partidas.
- O formato das saídas de ferramenta mudou (`by_distance`, cartões de mapa,
  `get_duels` em colunas). Quem lê essas saídas é só o modelo, mais os evals,
  que usam o `id` dos cartões.
