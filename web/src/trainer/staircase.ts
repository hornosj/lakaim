// Escada adaptativa (staircase) da psicofísica, sem dependências: dá para
// rodar no navegador, no robô e no harness com o mesmo código.
//
// Regra "2 para cima, 1 para baixo": duas vitórias seguidas deixam mais
// difícil, uma derrota deixa mais fácil. Converge para ~70,7% de sucesso
// (Levitt, 1971). O passo é multiplicativo e fica mais fino depois de
// algumas inversões, para assentar sem oscilar.

export interface StaircaseConfig {
  param: string; // o que está sendo adaptado (ex.: "speed")
  start: number;
  min: number;
  max: number;
  harderIs: "up" | "down"; // velocidade: mais alta é mais difícil
  step: number; // multiplicativo, > 1 (ex.: 1,12 = 12%)
  fineStep: number; // passo depois de `fineAfter` inversões
  fineAfter: number;
  upAfter: number; // vitórias seguidas para ficar mais difícil (2)
}

export interface StaircaseState {
  value: number;
  streak: number; // vitórias seguidas desde a última mudança
  lastDir: 0 | 1 | -1; // última direção de mudança: +1 mais difícil, -1 mais fácil
  reversals: number[]; // valores onde a direção inverteu
  trials: number;
}

export function startStaircase(c: StaircaseConfig): StaircaseState {
  return { value: clamp(c.start, c.min, c.max), streak: 0, lastDir: 0, reversals: [], trials: 0 };
}

function clamp(v: number, lo: number, hi: number) {
  return Math.max(lo, Math.min(hi, v));
}

/** registra o resultado de um teste e devolve o estado novo (não muta o anterior) */
export function stepStaircase(c: StaircaseConfig, s: StaircaseState, success: boolean): StaircaseState {
  const next: StaircaseState = { ...s, reversals: [...s.reversals], trials: s.trials + 1 };
  let dir: 0 | 1 | -1 = 0;
  if (success) {
    next.streak = s.streak + 1;
    if (next.streak >= c.upAfter) {
      dir = 1;
      next.streak = 0;
    }
  } else {
    next.streak = 0;
    dir = -1;
  }
  if (dir === 0) return next;
  if (s.lastDir !== 0 && dir !== s.lastDir) next.reversals.push(s.value);
  next.lastDir = dir;
  const f = next.reversals.length >= c.fineAfter ? c.fineStep : c.step;
  const harder = c.harderIs === "up" ? s.value * f : s.value / f;
  const easier = c.harderIs === "up" ? s.value / f : s.value * f;
  next.value = clamp(dir === 1 ? harder : easier, c.min, c.max);
  return next;
}

/** estimativa do ponto de equilíbrio: média geométrica das últimas inversões,
 *  descartando as primeiras (a fase de aproximação). null se não convergiu. */
export function equilibrium(reversals: number[], discard = 2, minUsed = 4): number | null {
  const used = reversals.slice(discard);
  if (used.length < minUsed) return null;
  const last = used.slice(-8);
  return Math.exp(last.reduce((a, v) => a + Math.log(v), 0) / last.length);
}
