//! Enemy detection by outline color (Lakaim).
//!
//! In Valorant the enemy has a fixed-color outline, chosen in the settings
//! (red, or purple and yellow in the colorblind modes). Per frame, we scan
//! the central area of the screen, mark the cells with pixels of that color, join
//! neighboring cells and return one box per group. No video leaves the PC:
//! only boxes (position and size), stamped on the Raw Input QPC clock.
//!
//! External observation, like the rest of the recorder: it reads the screen image via
//! Desktop Duplication (the same thing OBS uses), never the game process.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum EnemyColor {
    Red,
    Purple,
    Yellow,
}

impl EnemyColor {
    pub fn parse(s: &str) -> Option<Self> {
        match s.to_ascii_lowercase().as_str() {
            "red" | "vermelho" => Some(Self::Red),
            "purple" | "roxo" => Some(Self::Purple),
            "yellow" | "amarelo" => Some(Self::Yellow),
            _ => None,
        }
    }

    /// (hue band in degrees, minimum saturation, minimum brightness)
    fn hsv_gate(self) -> (f32, f32, f32, f32) {
        match self {
            // red wraps around zero on the color wheel: [345, 360) ∪ [0, 12]
            Self::Red => (345.0, 12.0, 0.55, 0.50),
            Self::Purple => (268.0, 305.0, 0.45, 0.50),
            Self::Yellow => (48.0, 66.0, 0.55, 0.60),
        }
    }

    /// The accepted hue band, in degrees (red wraps around zero: start > end).
    pub fn hue_range(self) -> (f32, f32) {
        let (h0, h1, _, _) = self.hsv_gate();
        (h0, h1)
    }

    #[inline]
    pub fn matches(self, r: u8, g: u8, b: u8) -> bool {
        let (h0, h1, smin, vmin) = self.hsv_gate();
        // quick reject before the float math: most of a frame is too dark or too gray
        let (mx, mn) = (r.max(g).max(b) as f32, r.min(g).min(b) as f32);
        if mx < vmin * 255.0 || mx - mn < smin * mx {
            return false;
        }
        match hsv(r, g, b) {
            Some((h, s, v)) if v >= vmin && s >= smin => {
                if h0 > h1 {
                    h >= h0 || h <= h1 // band that wraps around zero
                } else {
                    h >= h0 && h <= h1
                }
            }
            _ => false,
        }
    }
}

/// (hue in degrees, saturation, brightness); None for pure gray.
#[inline]
pub fn hsv(r: u8, g: u8, b: u8) -> Option<(f32, f32, f32)> {
    let (r, g, b) = (r as f32 / 255.0, g as f32 / 255.0, b as f32 / 255.0);
    let max = r.max(g).max(b);
    let min = r.min(g).min(b);
    let delta = max - min;
    if delta <= 1e-6 {
        return None;
    }
    let mut h = if max == r {
        60.0 * ((g - b) / delta)
    } else if max == g {
        60.0 * ((b - r) / delta + 2.0)
    } else {
        60.0 * ((r - g) / delta + 4.0)
    };
    if h < 0.0 {
        h += 360.0;
    }
    Some((h, delta / max, max))
}

/// 10° hue bands in the color census.
pub const HUE_BINS: usize = 36;
/// Minimum saturation and brightness for a pixel to enter the census: a vivid color,
/// like an outline's, and not a wall or the sky.
pub const CENSUS_S: f32 = 0.45;
pub const CENSUS_V: f32 = 0.45;

/// Color census of the central area of a BGRA frame: counts vivid-color pixels
/// per 10° hue band. Stores no image; it is used to calibrate the outline color
/// with a real match ("we saw yellow at 44°, the band starts at 48°").
pub fn hue_census(frame: &[u8], pitch: usize, w: usize, h: usize, roi: f32, stride: usize, hist: &mut [u64; HUE_BINS]) {
    let roi_w = (w as f32 * roi) as usize;
    let roi_h = (h as f32 * roi) as usize;
    let x0 = (w - roi_w) / 2;
    let y0 = (h - roi_h) / 2;
    let mut y = y0;
    while y < y0 + roi_h {
        let row = y * pitch;
        let mut x = x0;
        while x < x0 + roi_w {
            let i = row + x * 4;
            if let Some((hh, s, v)) = hsv(frame[i + 2], frame[i + 1], frame[i]) {
                if s >= CENSUS_S && v >= CENSUS_V {
                    hist[((hh / 10.0) as usize).min(HUE_BINS - 1)] += 1;
                }
            }
            x += stride;
        }
        y += stride;
    }
}

/// A box in SCREEN pixels, relative to the center (the crosshair): +x right, +y DOWN.
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
pub struct EnemyBox {
    pub cx: f32,
    pub cy: f32,
    pub w: f32,
    pub h: f32,
    /// top of the box (near the head), relative to the center
    pub top: f32,
    /// how many color cells the group has (the outline's "mass")
    pub cells: u32,
}

#[derive(Debug, Clone, Copy)]
pub struct DetectParams {
    pub color: EnemyColor,
    /// central fraction of the screen that is scanned (duels happen near the crosshair)
    pub roi: f32,
    /// sampling stride between rows, in pixels
    pub stride: usize,
    /// sampling stride along a row. 1: a far enemy's outline is ~1 px thick, and a
    /// vertical 1 px line on a fixed 3 px grid is either always or never sampled
    /// (2 times in 3, never): the Nov 29 labeled match lost most far enemies that way.
    pub stride_x: usize,
    /// cell side in pixels (a multiple of the stride)
    pub cell: usize,
    /// color samples needed for the cell to count
    pub min_hits: u32,
    /// cells needed for the group to become an enemy (filters out sparks, damage numbers, icons)
    pub min_cells: u32,
    /// empty cells tolerated between parts of the same outline
    pub bridge: usize,
}

impl Default for DetectParams {
    fn default() -> Self {
        Self { color: EnemyColor::Red, roi: 0.8, stride: 3, stride_x: 1, cell: 9, min_hits: 3, min_cells: 4, bridge: 1 }
    }
}

/// Detector with buffers reused across frames (no per-frame allocation).
pub struct Detector {
    p: DetectParams,
    grid: Vec<u32>,
    seen: Vec<bool>,
    stack: Vec<(usize, usize)>,
}

impl Detector {
    pub fn new(p: DetectParams) -> Self {
        Self { p, grid: Vec::new(), seen: Vec::new(), stack: Vec::new() }
    }

    /// `data` in BGRA, `pitch` in bytes per row.
    ///
    /// # Safety
    /// `data` must point to at least `pitch * h` valid bytes.
    pub unsafe fn detect_raw(&mut self, data: *const u8, pitch: usize, w: usize, h: usize, out: &mut Vec<EnemyBox>) {
        let slice = std::slice::from_raw_parts(data, pitch * h);
        self.detect(slice, pitch, w, h, out);
    }

    pub fn detect(&mut self, frame: &[u8], pitch: usize, w: usize, h: usize, out: &mut Vec<EnemyBox>) {
        out.clear();
        let p = self.p;
        let roi_w = (w as f32 * p.roi) as usize;
        let roi_h = (h as f32 * p.roi) as usize;
        let x0 = (w - roi_w) / 2;
        let y0 = (h - roi_h) / 2;
        let gw = roi_w / p.cell;
        let gh = roi_h / p.cell;
        if gw == 0 || gh == 0 {
            return;
        }
        self.grid.clear();
        self.grid.resize(gw * gh, 0);
        let mut y = 0;
        while y < gh * p.cell {
            let row = (y0 + y) * pitch;
            let gy = y / p.cell;
            let mut x = 0;
            while x < gw * p.cell {
                let i = row + (x0 + x) * 4;
                // BGRA
                if p.color.matches(frame[i + 2], frame[i + 1], frame[i]) {
                    self.grid[gy * gw + x / p.cell] += 1;
                }
                x += p.stride_x;
            }
            y += p.stride;
        }

        // groups of marked cells (neighborhood bridging up to `bridge` empty cells)
        self.seen.clear();
        self.seen.resize(gw * gh, false);
        let on = |g: &Vec<u32>, i: usize| g[i] >= p.min_hits;
        let reach = (p.bridge + 1) as isize;
        let (cxw, cyh) = (w as f32 / 2.0, h as f32 / 2.0);
        for start in 0..gw * gh {
            if self.seen[start] || !on(&self.grid, start) {
                continue;
            }
            let (mut minx, mut maxx, mut miny, mut maxy) = (usize::MAX, 0, usize::MAX, 0);
            let mut n = 0u32;
            self.stack.clear();
            self.stack.push((start % gw, start / gw));
            self.seen[start] = true;
            while let Some((cx, cy)) = self.stack.pop() {
                n += 1;
                minx = minx.min(cx);
                maxx = maxx.max(cx);
                miny = miny.min(cy);
                maxy = maxy.max(cy);
                for dy in -reach..=reach {
                    for dx in -reach..=reach {
                        let nx = cx as isize + dx;
                        let ny = cy as isize + dy;
                        if nx < 0 || ny < 0 || nx >= gw as isize || ny >= gh as isize {
                            continue;
                        }
                        let j = ny as usize * gw + nx as usize;
                        if !self.seen[j] && on(&self.grid, j) {
                            self.seen[j] = true;
                            self.stack.push((nx as usize, ny as usize));
                        }
                    }
                }
            }
            if n < p.min_cells {
                continue;
            }
            let px0 = (x0 + minx * p.cell) as f32;
            let px1 = (x0 + (maxx + 1) * p.cell) as f32;
            let py0 = (y0 + miny * p.cell) as f32;
            let py1 = (y0 + (maxy + 1) * p.cell) as f32;
            out.push(EnemyBox {
                cx: (px0 + px1) / 2.0 - cxw,
                cy: (py0 + py1) / 2.0 - cyh,
                w: px1 - px0,
                h: py1 - py0,
                top: py0 - cyh,
                cells: n,
            });
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const W: usize = 1920;
    const H: usize = 1080;
    const RED: (u8, u8, u8) = (235, 45, 60); // the default red outline, approximately

    fn frame() -> Vec<u8> {
        // map background: sand and gray tones, no saturated red
        let mut f = vec![0u8; W * H * 4];
        for y in 0..H {
            for x in 0..W {
                let i = (y * W + x) * 4;
                let v = (90 + (x * 7 + y * 3) % 60) as u8;
                f[i] = v.saturating_sub(20); // B
                f[i + 1] = v; // G
                f[i + 2] = v.saturating_add(15); // R
                f[i + 3] = 255;
            }
        }
        f
    }

    /// an outlined "dummy": a hollow 2 px rectangle, like an outline
    fn outline(f: &mut [u8], x0: usize, y0: usize, w: usize, h: usize, c: (u8, u8, u8)) {
        for y in y0..y0 + h {
            for x in x0..x0 + w {
                let edge = x < x0 + 2 || x >= x0 + w - 2 || y < y0 + 2 || y >= y0 + h - 2;
                if edge {
                    let i = (y * W + x) * 4;
                    f[i] = c.2;
                    f[i + 1] = c.1;
                    f[i + 2] = c.0;
                }
            }
        }
    }

    fn run(f: &[u8], color: EnemyColor) -> Vec<EnemyBox> {
        let mut d = Detector::new(DetectParams { color, ..Default::default() });
        let mut out = Vec::new();
        d.detect(f, W * 4, W, H, &mut out);
        out
    }

    #[test]
    fn finds_one_outlined_enemy_where_it_is() {
        let mut f = frame();
        // enemy to the right of and slightly above the crosshair: 40 x 110 px
        outline(&mut f, 1200, 420, 40, 110, RED);
        let boxes = run(&f, EnemyColor::Red);
        assert_eq!(boxes.len(), 1, "{boxes:?}");
        let b = boxes[0];
        let (ecx, ecy) = (1220.0 - 960.0, 475.0 - 540.0);
        assert!((b.cx - ecx).abs() < 12.0, "cx {}", b.cx);
        assert!((b.cy - ecy).abs() < 12.0, "cy {}", b.cy);
        assert!((b.h - 110.0).abs() < 20.0, "h {}", b.h);
        assert!((b.top - (420.0 - 540.0)).abs() < 10.0, "top {}", b.top);
    }

    /// a far enemy: a 1 px outline, at every alignment with the sampling grid
    #[test]
    fn a_far_enemy_with_a_thin_outline_is_found_at_any_alignment() {
        for off in 0..3 {
            let mut f = frame();
            let (x0, y0, w, h) = (1000 + off, 500 + off, 30, 66);
            for y in y0..y0 + h {
                for x in x0..x0 + w {
                    if x == x0 || x == x0 + w - 1 || y == y0 || y == y0 + h - 1 {
                        let i = (y * W + x) * 4;
                        f[i] = RED.2;
                        f[i + 1] = RED.1;
                        f[i + 2] = RED.0;
                    }
                }
            }
            // the 1 px top and bottom edges fall between sampled rows, so the two sides
            // can come out as two boxes; the analysis joins them (recording._merge_pieces)
            let boxes = run(&f, EnemyColor::Red);
            assert!(!boxes.is_empty() && boxes.len() <= 2, "offset {off}: {boxes:?}");
            for b in &boxes {
                assert!((b.h - 66.0).abs() < 20.0, "offset {off}: h {}", b.h);
            }
            let left = boxes.iter().map(|b| b.cx - b.w / 2.0).fold(f32::MAX, f32::min);
            let right = boxes.iter().map(|b| b.cx + b.w / 2.0).fold(f32::MIN, f32::max);
            assert!(right - left >= 25.0, "offset {off}: both sides {boxes:?}");
        }
    }

    #[test]
    fn two_enemies_are_two_boxes() {
        let mut f = frame();
        outline(&mut f, 700, 450, 30, 90, RED);
        outline(&mut f, 1250, 470, 30, 80, RED);
        assert_eq!(run(&f, EnemyColor::Red).len(), 2);
    }

    #[test]
    fn small_red_specks_are_ignored() {
        let mut f = frame();
        // damage number / spark: 6 x 6 px
        for y in 500..506 {
            for x in 1000..1006 {
                let i = (y * W + x) * 4;
                f[i] = RED.2;
                f[i + 1] = RED.1;
                f[i + 2] = RED.0;
            }
        }
        assert!(run(&f, EnemyColor::Red).is_empty());
    }

    #[test]
    fn other_colors_do_not_trigger_red() {
        let mut f = frame();
        outline(&mut f, 1200, 420, 40, 110, (60, 200, 90)); // green (ally/HUD)
        outline(&mut f, 800, 420, 40, 110, (240, 200, 40)); // yellow
        assert!(run(&f, EnemyColor::Red).is_empty());
        assert_eq!(run(&f, EnemyColor::Yellow).len(), 1);
    }

    #[test]
    fn outside_the_roi_is_ignored() {
        let mut f = frame();
        outline(&mut f, 20, 20, 40, 110, RED); // corner: HUD, minimap
        assert!(run(&f, EnemyColor::Red).is_empty());
    }

    #[test]
    fn hue_census_counts_vivid_colors_by_hue() {
        let mut f = frame();
        outline(&mut f, 800, 420, 40, 110, (240, 200, 40)); // yellow: hue ≈ 51°
        let mut hist = [0u64; HUE_BINS];
        hue_census(&f, W * 4, W, H, 0.8, 3, &mut hist);
        let yellow: u64 = hist[4]; // 48° falls in the 40–50° band
        assert!(yellow > 50, "{hist:?}");
        // the background (grayish sand) is not a vivid color
        let rest: u64 = hist.iter().sum::<u64>() - yellow;
        assert_eq!(rest, 0, "{hist:?}");
    }

    #[test]
    fn hsv_matches_the_gate_used_by_detection() {
        assert!(EnemyColor::Yellow.matches(240, 200, 40));
        let (h, s, v) = hsv(240, 200, 40).unwrap();
        assert!((h - 48.0).abs() < 1.0 && s > 0.8 && v > 0.9, "{h} {s} {v}");
        assert!(hsv(128, 128, 128).is_none());
    }

    #[test]
    fn fast_enough_for_high_refresh() {
        let mut f = frame();
        outline(&mut f, 1200, 420, 40, 110, RED);
        let mut d = Detector::new(DetectParams::default());
        let mut out = Vec::new();
        let t = std::time::Instant::now();
        for _ in 0..50 {
            d.detect(&f, W * 4, W, H, &mut out);
        }
        let per = t.elapsed().as_secs_f64() / 50.0 * 1000.0;
        // slow in debug; the limit applies to the release build
        if !cfg!(debug_assertions) {
            assert!(per < 4.0, "{per:.2} ms per frame");
        }
        eprintln!("detection: {per:.2} ms per frame (1080p)");
    }
}
