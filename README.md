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
navegador (aim trainer, Pointer Lock cru) ──POST /api/sessions──▶ backend Python
                                                                   └─ análise por alvo
```

Próximo passo: o backend roda numa Fly Machine e cada jogador ganha um Sprite
onde o agente analisa, guarda o histórico e escreve a leitura do coach, com o
LLM chamado pelo connector do Sprite (a chave nunca entra no código).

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
