//! Debug frames (opt-in, Lakaim): a reduced copy of the screen with what the
//! enemy detector saw, saved in the session's `debug/` folder so a person can
//! check the detection by eye. It never leaves the PC: the website only uploads
//! the parquet files.
//!
//! In each image:
//! - magenta: pixels that pass the outline color gate (any pixel of the 3×3 block);
//! - green: the boxes the detector reported (what becomes enemies.parquet);
//! - gray: the scanned area (ROI); outside it nothing is detected.
//!
//! Each file is named by the frame's QPC timestamp (`<ts_qpc>.png`), the clock of
//! enemies.parquet, so an image lines up exactly with its boxes.

use anyhow::Result;
use std::path::Path;

/// 1920×1080 → 640×360
pub const SCALE: usize = 3;
/// one image every this many milliseconds of recording
pub const EVERY_MS: u64 = 2000;

const MAGENTA: [u8; 3] = [255, 0, 255];
const GREEN: [u8; 3] = [0, 255, 64];
const GRAY: [u8; 3] = [128, 128, 128];

/// `frame` is BGRA with `pitch` bytes per row (at least `pitch * h` bytes).
#[allow(clippy::too_many_arguments)]
pub fn write_png(
    path: &Path,
    frame: &[u8],
    pitch: usize,
    w: usize,
    h: usize,
    color: vision::EnemyColor,
    roi: f32,
    boxes: &[vision::EnemyBox],
) -> Result<()> {
    let (ow, oh) = (w / SCALE, h / SCALE);
    let mut img = vec![0u8; ow * oh * 3];
    let n = (SCALE * SCALE) as u32;
    for oy in 0..oh {
        for ox in 0..ow {
            let (mut r, mut g, mut b, mut hit) = (0u32, 0u32, 0u32, false);
            for dy in 0..SCALE {
                let row = (oy * SCALE + dy) * pitch;
                for dx in 0..SCALE {
                    let i = row + (ox * SCALE + dx) * 4;
                    let (pb, pg, pr) = (frame[i], frame[i + 1], frame[i + 2]);
                    r += pr as u32;
                    g += pg as u32;
                    b += pb as u32;
                    hit |= color.matches(pr, pg, pb);
                }
            }
            let o = (oy * ow + ox) * 3;
            let px = if hit { MAGENTA } else { [(r / n) as u8, (g / n) as u8, (b / n) as u8] };
            img[o..o + 3].copy_from_slice(&px);
        }
    }

    let (cx, cy) = (w as f32 / 2.0, h as f32 / 2.0);
    let (rw, rh) = (w as f32 * roi, h as f32 * roi);
    rect(&mut img, ow, oh, (cx - rw / 2.0, cy - rh / 2.0, cx + rw / 2.0, cy + rh / 2.0), GRAY);
    for bx in boxes {
        let (x0, y0) = (cx + bx.cx - bx.w / 2.0, cy + bx.cy - bx.h / 2.0);
        rect(&mut img, ow, oh, (x0, y0, x0 + bx.w, y0 + bx.h), GREEN);
    }

    let file = std::io::BufWriter::new(std::fs::File::create(path)?);
    let mut enc = png::Encoder::new(file, ow as u32, oh as u32);
    enc.set_color(png::ColorType::Rgb);
    enc.set_depth(png::BitDepth::Eight);
    enc.set_compression(png::Compression::Fast);
    enc.write_header()?.write_image_data(&img)?;
    Ok(())
}

/// A 1-pixel rectangle outline, in FULL-resolution screen pixels.
fn rect(img: &mut [u8], ow: usize, oh: usize, (x0, y0, x1, y1): (f32, f32, f32, f32), c: [u8; 3]) {
    let s = SCALE as f32;
    let clamp = |v: f32, max: usize| (v / s).round().clamp(0.0, (max - 1) as f32) as usize;
    let (x0, x1, y0, y1) = (clamp(x0, ow), clamp(x1, ow), clamp(y0, oh), clamp(y1, oh));
    let mut put = |x: usize, y: usize| {
        let o = (y * ow + x) * 3;
        img[o..o + 3].copy_from_slice(&c);
    };
    for x in x0..=x1 {
        put(x, y0);
        put(x, y1);
    }
    for y in y0..=y1 {
        put(x0, y);
        put(x1, y);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn writes_a_reduced_png_with_the_matches_painted() {
        let (w, h) = (300usize, 150usize);
        let pitch = w * 4;
        let mut frame = vec![40u8; pitch * h];
        // a red square (BGRA) in the middle
        for y in 60..90 {
            for x in 140..160 {
                let i = y * pitch + x * 4;
                frame[i..i + 4].copy_from_slice(&[60, 45, 235, 255]);
            }
        }
        let dir = std::env::temp_dir().join(format!("lakaim-debug-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let p = dir.join("f.png");
        let b = vision::EnemyBox { cx: 0.0, cy: 0.0, w: 20.0, h: 30.0, top: -15.0, cells: 4 };
        write_png(&p, &frame, pitch, w, h, vision::EnemyColor::Red, 0.8, &[b]).unwrap();
        let dec = png::Decoder::new(std::fs::File::open(&p).unwrap());
        let mut r = dec.read_info().unwrap();
        let mut buf = vec![0; r.output_buffer_size()];
        let info = r.next_frame(&mut buf).unwrap();
        assert_eq!((info.width, info.height), (100, 50));
        let at = |x: usize, y: usize| &buf[(y * 100 + x) * 3..(y * 100 + x) * 3 + 3];
        assert_eq!(at(50, 25), &MAGENTA); // inside the red square
        assert_eq!(at(5, 25), &[40, 40, 40]); // background, untouched
        std::fs::remove_dir_all(dir).ok();
    }
}
