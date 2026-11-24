# 0001 — O agente mora num Sprite; a Machine pública só serve o site e repassa

Data: 2026-11-24 · Status: aceito

## Contexto

O Lakaim nasceu para a Hacksgiving 2026 da Fly.io, que exige um agente rodando
num **Sprite** e usando pelo menos um **Sprites Connector**. O agente precisa de
três coisas que um processo efêmero não dá:

- disco que persiste: sessões, memória do coach, conversa, gravações e cenários gerados;
- acesso ao Claude sem a chave de API morar no código ou no disco;
- um endereço público para os amigos usarem.

O Sprite tem disco persistente e dorme sozinho, mas a URL dele é privada:
exige o token inteiro da org (`org/id/token-id/valor`). Não há rede privada
documentada entre Sprite e Machine (6PN).

## Decisão

1. **O Sprite é o computador do agente** (`lakaim-joao`). O serviço `lakaim`
   (`sprite-env services`, porta 8080) roda o servidor em **modo motor**:
   - analisa a sessão;
   - guarda tudo em `/home/sprite/lakaim-data`;
   - roda o coach em segundo plano.
2. **O Claude chega pelo connector Anthropic** do gateway
   (`https://api.sprites.dev/v1/gateway/anthropic/<connection>`).
   - O gateway reconhece o Sprite pela assinatura da Fly e anexa a credencial.
   - O SDK recebe só uma chave de mentira (`sprites-gateway`).
   - A política do connector libera apenas sprites com o label `lakaim`.
3. **A Fly Machine pública** (`lakaim.fly.dev`, região `gru`, `auto_stop`) roda o
   mesmo servidor em **modo repasse** (`LAKAIM_UPSTREAM`):
   - serve o site compilado;
   - encaminha `/api/*` ao Sprite com o token no `Authorization: Bearer`;
   - guarda o token só como secret (`LAKAIM_UPSTREAM_TOKEN`).
4. Um único código-fonte (`backend/lakaim/server.py`) cobre os dois modos. Rotas
   que só fazem sentido no motor, como `/api/access` e `/api/admin/*`, existem
   apenas nele (`tests/test_proxy_mode.py`).

## Justificativa

- O disco do Sprite é a memória do jogador. Sem banco e sem volume para
  administrar, e o Sprite dorme junto.
- A chave do Claude fica na org da Fly, não no Sprite nem na Machine. Vazar o
  disco não vaza a chave.
- A Machine dorme sem tráfego e acorda no primeiro pedido. O custo fica perto de
  zero, e o Sprite nunca fica exposto direto.

## Consequências

- Todo pedido paga dois saltos: navegador → Machine → Sprite. Se o Sprite está
  dormindo, o primeiro pedido espera ele acordar. Os timeouts do repasse são
  generosos.
- O `sprite/deploy.ps1` precisa acordar o Sprite antes de enviar o pacote
  (commit `66321d3`).
- Uma Machine para N jogadores e um Sprite só: ver [0006](0006-um-coach-por-jogador-num-sprite-so.md).
