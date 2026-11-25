# 0011 — Os mapas do KovaaK's rodam no site por aproximação, e o coach cria variações como receita

Data: 2026-11-25 · Status: aceito

## Contexto

Os 749 mapas das playlists do dono ([ADR 0010](0010-nomes-do-kovaaks-e-modelos.md))
só existiam como cartões do coach, fora da busca padrão. O dono achou que
estavam "escondidos" e pediu duas coisas: poder **jogá-los** e usá-los como
**base para criar outros** mapas.

O arquivo `.sce` de cada mapa não é público. O que existe é a classificação de
cada um: categoria e subcategoria, tamanho, movimento e quantidade de alvos,
dificuldade e as fraquezas que trata.

## Decisão

1. **Aba Mapas no site** (`web/src/screens/MapsPanel.tsx`), com os 749 mapas, a
   busca e os filtros por categoria, fraqueza, nível e playlist. A ordem
   padrão é "em mais playlists".
   - Os mapas vêm de `GET /api/kovaaks/maps`, com gzip (~500 KB viram ~60 KB).
2. **Cada mapa vira uma `ScenarioSpec`** no navegador (`web/src/trainer/kvkMaps.ts`).
   - A base é a família do Lakaim mais parecida, no nível da dificuldade. O Expert é o Advanced mais 15% de velocidade e 15% de alvo menor.
   - A conversão troca o que a classificação diz: interação pela categoria, raio pelo tamanho, movimento emprestado da família que tem esse movimento e quantidade de alvos (o nome manda quando traz a contagem, como em "1w3ts").
   - Cada troca vira uma regra escrita em `origin.rules`, que aparece na aba e no resultado.
   - O tier é `kovaaks`. A família é a da base, então a sessão conta nas missões por grupo, mas **não entra na energia nem no Score** (a régua só lê os níveis do catálogo).
3. **"Abrir no KovaaK's"** usa o link da Steam das notas de versão do jogo:
   `steam://run/824270/?action=jump-to-scenario;name=<nome>`.
4. **Botão Jogar na conversa:** quando a leitura ou o chat do coach cita um mapa
   (ou uma variação) pelo nome exato, aparece "▶ Jogar <nome>". O prompt diz ao
   coach que os mapas rodam no site, sem chamá-los de idênticos.
5. **Variações do coach** (`create_map_variant`): o coach guarda uma **receita**
   em `kvk_variants.jsonl`, na pasta do jogador. A receita tem o mapa de base,
   as escalas de alvo e velocidade, a quantidade de alvos, a duração e o porquê.
   - O site monta a spec com a mesma conversão do mapa original.
   - As faixas são validadas no backend.
   - A mesma receita não se repete.
   - Tracking fica com um alvo só.

## Justificativa

- **Conversão em TypeScript, ao lado do catálogo:** os parâmetros das famílias
  moram em `catalog.ts`. Copiá-los para Python criaria duas fontes que divergem.
- **Receita, e não spec pronta, nas variações:** a variação herda qualquer
  melhoria da conversão, e o coach ajusta o que entende (maior, mais lento,
  menos alvos) sem precisar saber os números do motor.
- **Fora do Score:** é uma aproximação feita a partir de uma classificação de
  LLM. Pôr isso na régua contaminaria a medida de habilidade.

## Consequências

- O placar de um mapa no Lakaim **não se compara** com o do KovaaK's. A aba e o resultado dizem isso.
- O motor não tem movimento do jogador nem profundidade:
  - Movement Aiming vira o clicking da família;
  - o 3D vira zigue-zague na parede.
- A qualidade depende da classificação: 36 mapas têm confiança baixa, e a aba mostra a confiança de cada um.
- Prova:
  - `npm run bot -- --kvk` converte os 749 com zero valor fora da faixa;
  - o robô jogou 3 mapas de cada subcategoria, e as 33 sessões passaram na análise Python;
  - há 6 testes novos em `backend/tests/test_kvk_maps.py`.
