import { useEffect, useRef } from "react";
import { type Appearance, drawCrosshair, drawTarget } from "../trainer/appearance";
import { preloadCrosshair } from "../trainer/kvk";
import { drawScene, roomFor } from "../trainer/room";
import { project, wallPoint } from "../trainer/world";

/** A sala do Fio intermediário com três alvos e a mira: como a aparência fica na sessão. */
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
      // a câmera virada para a quina da direita e um pouco para baixo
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
    // a mira em imagem carrega depois: repinta quando chegar
    if (a.crosshair === "imagem" && a.crosshairImage) void preloadCrosshair(a.crosshairImage).then(paint);
    return () => {
      alive = false;
    };
  }, [a]);
  return <canvas ref={ref} className="preview" aria-label="Prévia da aparência" />;
}
