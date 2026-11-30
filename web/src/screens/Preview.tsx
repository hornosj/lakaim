import { useEffect, useRef } from "react";
import { type Appearance, drawCrosshair, drawTarget } from "../trainer/appearance";
import { preloadCrosshair } from "../trainer/kvk";
import { drawScene, roomFor } from "../trainer/room";
import { project, wallPoint } from "../trainer/world";
import { t } from "../i18n";

/** The intermediate PGT (fio) room with three targets and the crosshair: how the appearance looks in a session. */
export default function Preview({ a }: { a: Appearance }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    let alive = true;
    function paint() {
      const c = ref.current;
      if (!c || !alive) return;
      const dpr = window.devicePixelRatio || 1;
      c.width = c.clientWidth * dpr;
      c.height = c.clientHeight * dpr;
      const ctx = c.getContext("2d")!;
      const w = c.width;
      const h = c.height;
      // the camera turned toward the right corner and slightly down
      const cam = { yaw: 22, pitch: -12 };
      const fov = 115;
      const room = roomFor({ yaw: 22, pitch: 10 });
      drawScene(ctx, a, cam, w, h, fov, room, dpr);
      const dot = (yaw: number, pitch: number, on: boolean, hp?: number) => {
        const wp = project(wallPoint(yaw, pitch), cam, w, h, fov);
        if (wp) drawTarget(ctx, a, wp.sx, wp.sy, (wp.focal * 0.7) / wp.depth, on, hp, dpr);
      };
      dot(6, -9, false);
      dot(22, -12, true, 0.6);
      dot(14, -4, false);
      drawCrosshair(ctx, a, w * 0.5, h * 0.5, dpr, false);
    }
    paint();
    // an image crosshair loads later: repaint when it arrives
    if (a.crosshair === "imagem" && a.crosshairImage) void preloadCrosshair(a.crosshairImage).then(paint);
    return () => {
      alive = false;
    };
  }, [a]);
  return <canvas ref={ref} className="preview" aria-label={t("Appearance preview", "Prévia da aparência")} />;
}
