# 0006 — Um coach por jogador: código pessoal e pastas separadas num Sprite só

Data: 2026-11-24 · Status: aceito

## Contexto

O dono mandou o link para um amigo testar, e o amigo **via os dados do dono**:
um código de acesso só, um Sprite só e uma pasta só. Cada pessoa precisa do
próprio coach, com memória, sessões, gravações e conversa separadas.

Opções:

- contas com login;
- um Sprite por jogador. O plano Free tem 3 sprites, e a org já usa 3.
- um Sprite com pastas por jogador.

## Decisão (escolha do usuário)

1. **Código pessoal** (`backend/lakaim/players.py`).
   - É guardado **só como sha256** e comparado em tempo constante.
   - O código em claro aparece uma vez, na criação.
   - O header `x-lakaim-code` vai em todo pedido. A Machine só repassa; quem decide é o Sprite.
2. **Um Sprite, pastas separadas**:
   - o middleware resolve o jogador por pedido (contextvar);
   - o `store()` aponta para `players/<id>/`;
   - o coach só enxerga a pasta de quem está falando.
3. **O dono** nasce do sha256 do código dele (`LAKAIM_OWNER_CODE_SHA256`), que o
   `deploy.ps1` calcula a partir da variável de usuário `LAKAIM_ACCESS_CODE`.
   - O Sprite nunca vê o código do dono.
   - O dono herda os dados antigos soltos na raiz (`ensure_owner`).
4. **O painel Jogadores**, só para o dono, cria e revoga códigos.
5. **Teto para convidados**: 30 idas ao coach por dia (`LAKAIM_GUEST_LLM_PER_DAY`),
   porque eles gastam os créditos do dono. Acima disso, o chat responde 429 e a
   leitura fica com status `limit`.

## Justificativa

- É o menor passo que resolve o vazamento sem login, e-mail ou banco.
- Pastas por jogador mantêm o modelo de "disco é memória" do
  [0001](0001-agente-no-sprite-machine-so-repassa.md).

## Consequências

- O código antigo do dono foi trocado, porque o amigo o tinha.
- Os dados que o amigo gerou antes da mudança ficaram misturados na pasta do
  dono. Foram limpos à mão e movidos para `lakaim-data/lixeira/`.
- O isolamento foi provado no site público com dois jogadores (0/0/0, 404 e 403,
  401 depois de revogado). As rotas de admin respondiam na Machine; o bug foi
  corrigido e virou teste.
- A liga ([0007](0007-regua-provisoria-e-gamificacao-derivada.md)) lê todos os
  jogadores do Sprite, mas só expõe nome, %, Score e XP da semana.
- Um Sprite por jogador continua possível depois: a pasta do jogador já é a unidade.
