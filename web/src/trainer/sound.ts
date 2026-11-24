// Hitsounds: os sintetizados com Web Audio (nenhum arquivo, nenhuma latência
// de carregamento) e os do pacote do KovaaK's ("kvk:<arquivo>", em /kvk/sounds),
// decodificados uma vez no clique que trava o mouse e tocados no mesmo quadro.

import { preloadSound, readyBuffer } from "./kvk";

export type SynthKill = "nenhum" | "clique" | "sino" | "pop" | "moeda";
/** um sintetizado ou um som do pacote: "kvk:Bell5.ogg" */
export type KillSound = SynthKill | `kvk:${string}`;
export type SlotSound = "nenhum" | "sintetico" | `kvk:${string}`;

export interface SoundSettings {
  kill: KillSound;
  trackTick: boolean; // tique contínuo enquanto a mira está no alvo (tracking/switching)
  miss: boolean; // som no clique que erra
  volume: number; // 0..1
  // os que vieram com o pacote do KovaaK's (padrões mantêm o comportamento antigo)
  tickSound?: SlotSound; // "sintetico" = o tique de sempre
  missSound?: SlotSound; // "sintetico" = o som abafado de sempre
  spawn?: SlotSound; // som quando um alvo nasce
}

export const DEFAULT_SOUND: SoundSettings = { kill: "clique", trackTick: true, miss: false, volume: 0.5 };

export const KILL_SOUNDS: { id: SynthKill; label: string }[] = [
  { id: "clique", label: "Clique" },
  { id: "sino", label: "Sino" },
  { id: "pop", label: "Pop" },
  { id: "moeda", label: "Moeda" },
  { id: "nenhum", label: "Sem som" },
];

export const kvkFile = (s: string | undefined): string | null => (s && s.startsWith("kvk:") ? s.slice(4) : null);

/** Nome amigável: "kvk:Bell5.ogg" -> "Bell5". */
export function soundLabel(s: string | undefined): string {
  const f = kvkFile(s);
  if (f) return f.replace(/\.(ogg|wav)$/i, "");
  return KILL_SOUNDS.find((k) => k.id === s)?.label ?? (s === "sintetico" ? "Sintetizado" : "Sem som");
}

const TICK_EVERY_MS = 90;

export class Sounds {
  private ctx: AudioContext | null = null;
  private lastTick = 0;

  constructor(private s: SoundSettings) {}

  /** precisa ser chamado num gesto do usuário (o clique que trava o mouse) */
  unlock() {
    if (this.ctx || this.s.volume <= 0) return;
    try {
      this.ctx = new AudioContext({ latencyHint: "interactive" });
    } catch {
      this.ctx = null;
      return;
    }
    // os do pacote decodificam agora, durante a contagem regressiva
    for (const s of [this.s.kill, this.s.tickSound, this.s.missSound, this.s.spawn]) {
      const f = kvkFile(s);
      if (f) void preloadSound(this.ctx, f);
    }
  }

  close() {
    this.ctx?.close().catch(() => undefined);
    this.ctx = null;
  }

  /** Toca o som do pacote; devolve false se não deu (ainda carregando ou sem suporte). */
  private sample(file: string, gain = 1): boolean {
    const ctx = this.ctx!;
    const buf = readyBuffer(file);
    if (!buf) {
      if (buf === undefined) void preloadSound(ctx, file);
      return false;
    }
    const src = ctx.createBufferSource();
    src.buffer = buf;
    const g = ctx.createGain();
    g.gain.value = this.s.volume * gain;
    src.connect(g);
    g.connect(ctx.destination);
    src.start();
    return true;
  }

  private env(start: number, peak: number, decay: number): GainNode {
    const ctx = this.ctx!;
    const g = ctx.createGain();
    g.gain.setValueAtTime(0.0001, start);
    g.gain.exponentialRampToValueAtTime(Math.max(0.0002, peak * this.s.volume), start + 0.003);
    g.gain.exponentialRampToValueAtTime(0.0001, start + decay);
    g.connect(ctx.destination);
    return g;
  }

  private tone(freq: number, type: OscillatorType, peak: number, decay: number, glideTo?: number) {
    const ctx = this.ctx!;
    const t = ctx.currentTime;
    const o = ctx.createOscillator();
    o.type = type;
    o.frequency.setValueAtTime(freq, t);
    if (glideTo) o.frequency.exponentialRampToValueAtTime(glideTo, t + decay);
    o.connect(this.env(t, peak, decay));
    o.start(t);
    o.stop(t + decay + 0.02);
  }

  private noise(peak: number, decay: number, highpass: number) {
    const ctx = this.ctx!;
    const t = ctx.currentTime;
    const len = Math.floor(ctx.sampleRate * (decay + 0.02));
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const d = buf.getChannelData(0);
    for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
    const src = ctx.createBufferSource();
    src.buffer = buf;
    const f = ctx.createBiquadFilter();
    f.type = "highpass";
    f.frequency.value = highpass;
    src.connect(f);
    f.connect(this.env(t, peak, decay));
    src.start(t);
  }

  private synthKill(kind: SynthKill) {
    switch (kind) {
      case "clique":
        this.noise(0.9, 0.035, 2500);
        this.tone(1800, "square", 0.25, 0.03);
        break;
      case "sino":
        this.tone(1320, "sine", 0.7, 0.35);
        this.tone(2640, "sine", 0.2, 0.2);
        break;
      case "pop":
        this.tone(900, "sine", 0.9, 0.09, 220);
        break;
      case "moeda":
        this.tone(988, "square", 0.25, 0.07);
        window.setTimeout(() => this.ctx && this.tone(1319, "square", 0.25, 0.16), 60);
        break;
    }
  }

  kill() {
    if (!this.ctx) return;
    const f = kvkFile(this.s.kill);
    if (f) {
      if (!this.sample(f)) this.synthKill("clique"); // nunca um abate mudo
      return;
    }
    this.synthKill(this.s.kill as SynthKill);
  }

  tick(now: number) {
    if (!this.ctx || !this.s.trackTick || now - this.lastTick < TICK_EVERY_MS) return;
    this.lastTick = now;
    const f = kvkFile(this.s.tickSound);
    if (f && this.sample(f, 0.6)) return;
    if (this.s.tickSound === "nenhum") return;
    this.tone(2200, "triangle", 0.18, 0.025);
  }

  miss() {
    if (!this.ctx || !this.s.miss) return;
    const f = kvkFile(this.s.missSound);
    if (f && this.sample(f)) return;
    this.tone(160, "sine", 0.5, 0.07, 90);
  }

  spawn() {
    if (!this.ctx) return;
    const f = kvkFile(this.s.spawn);
    if (f) this.sample(f, 0.8);
  }
}
