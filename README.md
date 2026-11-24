# Lakaim

Coach de mira pessoal. Você treina no navegador; o Lakaim mede o **mecanismo**
de cada movimento (reação, direção, overshoot, correções, atraso ao realinhar)
e um agente lê esses números e o seu histórico para dizer o que treinar.

Evolução direta do [aimscope](https://github.com/hornosj/aimscope): as medidas
cinemáticas (reamostragem, segmentação em bouts, SPARC, tremor) vêm do sensor
dele. O trainer no navegador, a análise contra o alvo real, a web e o agente
são novos, feitos para a Hacksgiving 2026 da Fly.io.

## Como funciona

```
navegador (aim trainer) ──▶ Fly Machine (site + repasse) ──Bearer──▶ Sprite do jogador
                                                                      ├─ análise por alvo
                                                                      ├─ disco: sessões, memória, chat
                                                                      └─ coach (laço de ferramentas)
                                                                           │ connector Anthropic
                                                                           ▼
                                                              api.sprites.dev/v1/gateway/anthropic/<id>
```

- **O Sprite é o computador do agente.** O serviço `lakaim` (porta 8080) analisa
  a sessão, guarda tudo no disco persistente (`/home/sprite/lakaim-data`) e o
  coach escreve a leitura em segundo plano. O Claude chega pelo **connector
  Anthropic** do gateway: o Sprite não guarda chave nenhuma, e a política do
  connector só libera sprites com o label `lakaim`.
- **O coach** (`lakaim.coach`) é um laço sobre a Messages API com ferramentas
  que só leem números reais (`list_sessions`, `get_session`, `get_trials`,
  `compare_sessions`) e uma memória durável (`read_memory`, `remember`). O
  modelo redige; a medição é do sensor.
- **O servidor** (`lakaim.server`) tem dois modos: motor (no Sprite) e repasse
  (`LAKAIM_UPSTREAM` + `LAKAIM_UPSTREAM_TOKEN`, na Machine).

### Sprite

```powershell
sprite create --skip-console --label lakaim lakaim-<jogador>
.\sprite\deploy.ps1 -Sprite lakaim-<jogador> -Connection <id do connector anthropic>
```

O `deploy.ps1` compila o front, empacota o que o git conhece e roda o
`sprite/setup.sh` lá dentro (troca o código, mantém o venv e os dados, recria o
serviço). `sprite/smoke.sh` e `sprite/chat_smoke.sh` testam de dentro.

### Machine pública (https://lakaim.fly.dev)

O `Dockerfile` compila o front e roda o servidor em modo repasse. O `fly.toml`
aponta `LAKAIM_UPSTREAM` para o Sprite, e a máquina dorme sem tráfego. Dois
secrets:

- `LAKAIM_UPSTREAM_TOKEN`: o token da org de Sprites, INTEIRO
  (`org/id/token-id/valor`); só a última parte dá 401.
- `LAKAIM_ACCESS_CODE`: o código de acesso do site. Enquanto não houver contas,
  todo visitante cai no mesmo Sprite, e sem o código qualquer um gastaria os
  créditos do Claude e escreveria na memória do coach.

```powershell
fly deploy --app lakaim --remote-only --ha=false
```

No Windows, mande os secrets por arquivo (`cmd /c "fly secrets import < arquivo"`):
pelo pipe do PowerShell 5.1 o texto chega com BOM e o nome do primeiro secret
é recusado.

- `web/`: React + TypeScript. O trainer é um canvas com Pointer Lock
  (`unadjustedMovement`, o count cru do mouse) lido por `pointerrawupdate`.
  Câmera e alvos numa parede 3D (`src/trainer/world.ts`).
- `backend/`: Python. `lakaim.analyze` transforma a sessão (schema 1,
  `web/src/trainer/types.ts`) nas medidas; `lakaim.server` é o FastAPI.

## Rodar

```powershell
cd backend; python -m venv .venv; .\.venv\Scripts\python -m pip install -e ".[dev]"
cd ..\web; npm install; npm run build
cd ..\backend; .\.venv\Scripts\python -m uvicorn lakaim.server:app --port 8000
```

Abra http://localhost:8000 no Chrome ou no Edge (o Firefox não tem
`pointerrawupdate` e aplica a aceleração do sistema).

## Testes

```powershell
cd backend; .\.venv\Scripts\python -m pytest
cd web; npm run typecheck
```

Os testes geram sessões sintéticas com propriedades conhecidas (reação,
overshoot, correção lenta, atraso no tracking) e exigem que cada medida
recupere o que foi injetado. As sintéticas imitam a mão real da primeira
sessão: 0,028°/count, tremor de ±4 counts e a mão ainda em movimento quando o
alvo nasce. Depois de mudar uma medida, `python -m lakaim.reanalyze` refaz o
histórico guardado.

## Medidas

| Cenário | Medida | O que é |
|---|---|---|
| Flick | Reação | spawn → início do movimento RUMO ao alvo (a componente da velocidade na direção dele, do pé da rampa). A mão ainda escorrega do abate anterior, então o movimento total não serve |
| Flick | Antecipação | movimento rumo ao alvo que começa antes de 100 ms: aposta, não reação. Fica fora da média da reação e vira uma taxa própria |
| Flick | Erro de direção | ângulo entre os primeiros 40 ms do movimento e a direção do alvo |
| Flick | Overshoot | quanto a mira passou do CENTRO do alvo, na linha spawn → alvo |
| Flick | Correções | submovimentos depois do primeiro, até o abate, que deslocam a mira ≥ 0,2° (deslocamento líquido: o vaivém do tremor não conta) |
| Flick | Eficiência | distância até o alvo / caminho percorrido |
| Tracking | Tempo na mira | fração do tempo com a mira dentro do alvo |
| Tracking | À frente / atrás | erro de yaw com sinal na direção do movimento do alvo |
| Tracking | Atraso ao realinhar | inversão do alvo → a mira vira junto (acima de 350 ms = perdido) |
