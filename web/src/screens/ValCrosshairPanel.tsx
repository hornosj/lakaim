import { useEffect, useRef, useState } from "react";
import type { Appearance } from "../trainer/appearance";
import { drawValCrosshair, fromProfile, parseCode, toCode, type ValCrosshair } from "../trainer/valcrosshair";
import { valorantCrosshairProfile } from "../recorder";
import { t } from "../i18n";

/** Your Valorant crosshair in the trainer: paste the profile code, or let the recorder read it from the game's settings. */
export default function ValCrosshairPanel(p: { appearance: Appearance; onAppearance: (a: Appearance) => void }) {
  const a = p.appearance;
  const [code, setCode] = useState(a.valorant ? toCode(a.valorant) : "");
  const [msg, setMsg] = useState<string | null>(null);
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const ctx = c.getContext("2d")!;
    ctx.fillStyle = "#4b5563";
    ctx.fillRect(0, 0, c.width, c.height);
    if (a.valorant) drawValCrosshair(ctx, a.valorant, c.width / 2, c.height / 2, 2);
  }, [a.valorant]);

  function use(ch: ValCrosshair, from: string) {
    p.onAppearance({ ...a, crosshair: "valorant", valorant: ch, crosshairScale: a.crosshair === "valorant" ? a.crosshairScale : 1 });
    setCode(toCode(ch));
    setMsg(from);
  }

  async function fromGame() {
    setMsg(t("Reading Valorant's settings…", "Lendo as configurações do Valorant…"));
    try {
      const prof = await valorantCrosshairProfile();
      const ch = fromProfile(prof);
      if (!ch) {
        setMsg(t("The recorder found no crosshair in Valorant's settings on this PC. Paste the code instead.",
          "O gravador não achou mira nas configurações do Valorant neste PC. Cole o código."));
        return;
      }
      use(ch, t(`Your active profile "${ch.name ?? ""}" from Valorant.`, `Seu perfil ativo "${ch.name ?? ""}" do Valorant.`));
    } catch {
      setMsg(t("Open the Lakaim recorder (0.3.5 or newer) to read it from the game, or paste the code.",
        "Abra o gravador do Lakaim (0.3.5 ou mais novo) para ler do jogo, ou cole o código."));
    }
  }

  return (
    <div className="valcross">
      <div className="valcross-row">
        <canvas ref={canvas} width={96} height={96} className="valcross-preview" aria-label={t("Crosshair preview", "Prévia da mira")} />
        <div>
          <strong>{t("Your Valorant crosshair", "Sua mira do Valorant")}</strong>
          <p className="muted">
            {t("Same pixels as in the game. In Valorant: Settings → Crosshair → Export, then paste it here.",
              "Os mesmos pixels do jogo. No Valorant: Configurações → Mira → Exportar, e cole aqui.")}
          </p>
          <div className="valcross-actions">
            <input value={code} placeholder="0;P;c;5;h;0;0l;4;0o;2;0a;1;0f;0;1b;0" onChange={(e) => setCode(e.target.value)} spellCheck={false} />
            <button type="button" onClick={() => {
              const ch = parseCode(code);
              if (ch) use(ch, t("Crosshair from the code.", "Mira a partir do código."));
              else setMsg(t("That is not a Valorant crosshair code (it starts with 0;).", "Isso não é um código de mira do Valorant (começa com 0;)."));
            }}>{t("Use code", "Usar código")}</button>
            <button type="button" onClick={() => void fromGame()}>{t("Read from Valorant", "Ler do Valorant")}</button>
          </div>
          {msg && <p className="muted">{msg}</p>}
        </div>
      </div>
    </div>
  );
}
