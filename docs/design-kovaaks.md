# Pacote do KovaaK's no trainer

Status: **publicado** em 24/11/2026 (commit `7f5b4e6`), no Sprite `lakaim-joao` e na Machine
`lakaim.fly.dev`; conferido no navegador local e por HTTP no site público.

O dono trouxe o pacote "KVK Settings 2025" (um `.zip` de settings do KovaaK's) e
pediu os visuais, as miras e os sons dele no Lakaim.

## O que foi para o site

| Peça | Onde | Quantos |
|---|---|---|
| Sons (`.ogg` e `.wav`) | `web/public/kvk/sounds/` | 480 |
| Miras (`.png`) | `web/public/kvk/crosshairs/` | 73 |
| Temas, compilados | `web/public/kvk/themes.json` | 138 |
| Listas e settings do autor | `web/public/kvk/manifest.json` | — |

São ~11 MB, servidos em `/kvk` (o `server.py` monta a pasta quando ela existe
no `dist`). Eles só baixam sob demanda:
- o manifesto e os temas, quando a aba abre;
- cada mira e cada som, quando é escolhido;
- o som da sessão, decodificado no clique que trava o mouse, durante a contagem.

**Decisão do dono: embutir tudo no site.** A alternativa era importar o `.zip`
no navegador de cada um. O pacote tem sons tirados de jogos (Quake 3, Overwatch,
CS), vozes de anime e miras com personagens, e o risco de publicar isso num site
público foi apresentado antes da escolha.

### Como regenerar

```powershell
# extraia o .zip numa pasta e:
cd web
node scripts/kvk-pack.mjs "<pasta extraída>" public/kvk "KVK Settings 2025"
```

**O que o script faz:**
- lê só dados e não executa nada do pacote;
- aceita JSON em UTF-8 ou UTF-16;
- converte os tints do Unreal (lineares) para sRGB;
- descarta os `.sfk` (cache de editor de áudio) e o `mycrosshair.png~`;
- tira as settings do autor do `PrimaryUserSettings.json`.

O pacote também traz `UI.json`, `Palette.ini` e `New Aimlab Themes.zip`. Eles
são do HUD do KovaaK's e do Aim Lab e não se aplicam ao Lakaim.

## Como o Lakaim usa

**Aba "KovaaK's"** (`web/src/screens/KvkPanel.tsx`):
- **"Aplicar as settings do pacote":**
  - aplica o tema `clover-alternate`, o abate `saya_kick_deeper`, o spawn
    `Bell5` e desliga o som de erro (o volume de erro do autor é 0);
  - a sens e o FOV do autor (42 cm/360, 800 DPI, FOV 103) só entram com uma
    caixa marcada à parte, porque o Lakaim mede o braço do jogador.
- **Tema:** 138 temas com busca. Cada um aparece como uma amostra da parede, do
  chão e da cor do alvo.
- **Mira:** a grade das 73 miras e a escala (0,25× a 3×). A mira desenha no
  tamanho nativo em pixels de tela, centrada, como no KovaaK's. As 8 imagens de
  1920×1080 são overlays de tela inteira.
- **Sons:** quatro tipos (abate, spawn, erro e tique) e uma lista dos 480 com
  busca. O clique toca o som e o atribui ao tipo selecionado.

**Do tema do KovaaK's para a aparência do Lakaim** (`trainer/kvk.ts`, `themeAppearance`):
- **Superfícies:** o KovaaK's tinge materiais com textura. Sem as texturas, cada
  material vira uma cor-base aproximada (mármore, tijolo, madeira, concreto,
  grade…) multiplicada pelo tint e com um pouco de luz (`fullBright`).
  Materiais em placas ganham as linhas da grade.
- **Sala:** a parede da frente, o chão, o teto e as laterais têm cores sólidas
  (`floorColor`, `ceilColor`, `sideColor`, opcionais na `Appearance`).
- **Alvo:** a cor do corpo do inimigo. Com a mira em cima, a cor muda só se o
  tema muda a cor ao olhar (`changeEnemyColorOnLookAt`) ou ao acertar.

**Sons** (`trainer/sound.ts`):
- Um som do pacote é `kvk:<arquivo>` em `kill`, `spawn`, `missSound` e
  `tickSound`, e os padrões antigos continuam valendo.
- Se o som ainda não decodificou, ou se o navegador não toca Ogg, o abate cai
  no clique sintetizado: nunca há abate mudo.
- O spawn toca quando aparece um alvo com id novo (`engine.ts`).

## Verificado

- **No navegador**, num servidor local na porta 8010:
  - os 480 sons decodificam (`decodeAudioData`, inclusive os `.wav` e os nomes
    com espaço) e as 73 miras carregam;
  - o botão de aplicar salvou o tema, os sons e a mira no `localStorage`;
  - a tela da sessão (antes de travar o mouse) mostra a sala do
    `clover-alternate` e a mira `PopDot`;
  - nenhum erro no console.
- `npm run typecheck`, `npm run build` e os 146 testes do backend passam.
- **Falta o teste humano:** jogar uma sessão com o mouse travado e ouvir o
  abate e o spawn, porque o navegador automatizado não trava o mouse.
