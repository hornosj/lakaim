//! Screen capture via DXGI Desktop Duplication.
//!
//! Key design point: `DXGI_OUTDUPL_FRAME_INFO.LastPresentTime` comes in
//! QueryPerformanceCounter units — the SAME time base as Raw Input.
//! Mouse↔screen synchronization is solved by construction.
//!
//! We don't record video: per frame, we reduce a central ROI to a 3×3 grid of
//! mean luminance and write to screen.parquet the absolute delta per cell
//! + the global delta. The Python sensor detects visual events (target spawn,
//! kill-pop) offline from that signal. Light on disk (~KB/min), zero ffmpeg.
//!
//! The duplication DROPS on every display mode change (the game opening in
//! fullscreen, alt-tab, resolution change, UAC): Windows returns
//! DXGI_ERROR_ACCESS_LOST. The first real Valorant match (2026-11-25)
//! lost everything because of this: the capture gave up on the first ACCESS_LOST,
//! at 4.7 s of 303 s. Now the duplication is REOPENED (every 250 ms until it comes
//! back) and follows the monitor of the foreground fullscreen window (the game),
//! not "monitor 0". Time without screen goes to screen_stats.json (lost_s).
//!
//! Limitation: EXCLUSIVE fullscreen may not deliver frames to Desktop
//! Duplication — play in borderless window (same as for OBS Display Capture).

use anyhow::{anyhow, Context, Result};
use std::fs::File;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicI64, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};

use arrow_array::{Float32Array, Int32Array, Int64Array, RecordBatch};
use arrow_schema::{DataType, Field, Schema};
use parquet::arrow::ArrowWriter;
use parquet::basic::{Compression, ZstdLevel};
use parquet::file::properties::WriterProperties;

use serde::Serialize;
use windows::core::Interface;
use windows::Win32::Graphics::Direct3D::{D3D_DRIVER_TYPE_UNKNOWN, D3D_FEATURE_LEVEL};
use windows::Win32::Graphics::Direct3D11::{
    D3D11CreateDevice, ID3D11Device, ID3D11DeviceContext, ID3D11Texture2D,
    D3D11_CPU_ACCESS_READ, D3D11_CREATE_DEVICE_FLAG, D3D11_MAPPED_SUBRESOURCE, D3D11_MAP_READ,
    D3D11_SDK_VERSION, D3D11_TEXTURE2D_DESC, D3D11_USAGE_STAGING,
};
use windows::Win32::Graphics::Dxgi::{
    CreateDXGIFactory1, IDXGIAdapter, IDXGIAdapter1, IDXGIFactory1, IDXGIOutput, IDXGIOutput1,
    IDXGIOutputDuplication, IDXGIResource, DXGI_ERROR_ACCESS_LOST, DXGI_ERROR_WAIT_TIMEOUT,
    DXGI_OUTDUPL_FRAME_INFO, DXGI_OUTPUT_DESC,
};

const GRID: usize = 3; // 3x3 cells in the central ROI (aggregated from the fine grid)
const ROI_FRACTION: f32 = 0.6; // central 60% of the screen (where the game happens)
// Internal FINE grid: basis for the change centroid (target position).
// 48x27 = same 16:9 ratio; not stored — only the derived cx/cy/cw.
const FINE_X: usize = 48;
const FINE_Y: usize = 27;
/// wait between attempts to reopen the duplication
const RETRY: Duration = Duration::from_millis(250);
/// how often we check whether the game moved to another monitor
const FOLLOW_EVERY: Duration = Duration::from_secs(1);
/// the color census runs on one frame every N (cheap, but it doesn't need all of them)
const CENSUS_EVERY: u64 = 15;

#[derive(Debug, Clone, Serialize)]
pub struct ScreenStats {
    pub frames: u64,
    pub duration_s: f64,
    pub mean_fps: f64,
    /// dimensions of the last captured monitor
    pub width: u32,
    pub height: u32,
    /// Lakaim: frames with at least one detected enemy, and the total number of boxes.
    pub enemy_frames: u64,
    pub enemy_boxes: u64,
    /// how many times Windows dropped the duplication (mode change, alt-tab, UAC)
    pub access_lost: u64,
    /// how many times it was reopened (after dropping or switching monitors)
    pub reopens: u64,
    /// monitor switches following the foreground fullscreen window
    pub monitor_switches: u64,
    /// failed attempts to open the duplication
    pub open_failures: u64,
    /// seconds WITHOUT screen capture (between dropping and coming back)
    pub lost_s: f64,
    pub last_error: Option<String>,
    /// the captured monitors: "\\.\DISPLAY1 1920x1080"
    pub outputs: Vec<String>,
    /// color census: vivid-color pixels (s, v >= 0.45) per 10° hue band,
    /// in the central area, over `hue_frames` frames. Calibrates the outline color without video.
    pub hue_hist: Vec<u64>,
    pub hue_frames: u64,
    /// the accepted hue band for the chosen color, in degrees
    pub enemy_hue_range: Option<(f32, f32)>,
}

/// Live state of the screen capture, for the recorder's /status.
#[derive(Default)]
pub struct ScreenLive {
    pub frames: AtomicU64,
    pub enemy_frames: AtomicU64,
    pub enemy_boxes: AtomicU64,
    pub capturing: AtomicBool,
    pub reopens: AtomicU64,
    /// QPC of the last frame (0 = none yet)
    pub last_frame_qpc: AtomicI64,
    pub last_error: Mutex<Option<String>>,
}

pub struct ScreenCapture {
    thread: JoinHandle<Result<ScreenStats>>,
    stop: Arc<AtomicBool>,
    live: Arc<ScreenLive>,
}

impl ScreenCapture {
    /// `enemies`: Lakaim — the outline color and the path of enemies.parquet.
    /// Also returns a warning if the FIRST open failed (it keeps retrying).
    /// `debug_dir`: Lakaim — save debug frames there (see crate::debug); needs `enemies`.
    pub fn start(
        out_path: PathBuf,
        enemies: Option<(vision::EnemyColor, PathBuf)>,
        debug_dir: Option<PathBuf>,
    ) -> Result<(ScreenCapture, Option<String>)> {
        let stop = Arc::new(AtomicBool::new(false));
        let live = Arc::new(ScreenLive::default());
        let (tx_ready, rx_ready) = std::sync::mpsc::channel::<Result<Option<String>>>();
        let stop2 = stop.clone();
        let live2 = live.clone();
        let thread = std::thread::Builder::new()
            .name("lakaim-screen".into())
            .spawn(move || capture_loop(out_path, enemies, debug_dir, stop2, live2, tx_ready))?;
        let warning = rx_ready
            .recv()
            .map_err(|_| anyhow!("screen thread died during initialization"))??;
        Ok((ScreenCapture { thread, stop, live }, warning))
    }

    pub fn live(&self) -> Arc<ScreenLive> {
        self.live.clone()
    }

    pub fn live_frames(&self) -> u64 {
        self.live.frames.load(Ordering::Relaxed)
    }

    pub fn stop(self) -> Result<ScreenStats> {
        self.stop.store(true, Ordering::Relaxed);
        self.thread
            .join()
            .map_err(|_| anyhow!("panic in the screen thread"))?
    }
}

/// Samples the FINE luminance grid of the central ROI of a mapped BGRA frame.
fn sample_fine(data: *const u8, pitch: usize, w: usize, h: usize, out: &mut [f32]) {
    let roi_w = (w as f32 * ROI_FRACTION) as usize;
    let roi_h = (h as f32 * ROI_FRACTION) as usize;
    let x0 = (w - roi_w) / 2;
    let y0 = (h - roi_h) / 2;
    for fy in 0..FINE_Y {
        let y = y0 + fy * roi_h / FINE_Y + roi_h / (2 * FINE_Y);
        for fx in 0..FINE_X {
            let x = x0 + fx * roi_w / FINE_X + roi_w / (2 * FINE_X);
            let p = unsafe { data.add(y * pitch + x * 4) };
            // BGRA -> approximate luma (B+2G+R)/4, integer and fast
            let (b, g, r) = unsafe { (*p as u32, *p.add(1) as u32, *p.add(2) as u32) };
            out[fy * FINE_X + fx] = ((b + 2 * g + r) / 4) as f32;
        }
    }
}

/// Derives from the fine grid: 3x3 cells (mean), and the centroid of |delta| in
/// normalized ROI coordinates: cx,cy ∈ [-1,1], +x right, +y DOWN
/// (screen convention; the Python sensor flips y when matching against the kinematics).
/// cw = total mass of change (so Python can filter out frames with no signal).
fn derive(fine: &[f32], prev: &[f32], cells: &mut [f32; GRID * GRID]) -> (f32, f32, f32, f32) {
    let mut cell_acc = [0f32; GRID * GRID];
    let mut cell_n = [0u32; GRID * GRID];
    let (mut wsum, mut wx, mut wy) = (0f64, 0f64, 0f64);

    for fy in 0..FINE_Y {
        let cy = fy * GRID / FINE_Y;
        for fx in 0..FINE_X {
            let cxi = fx * GRID / FINE_X;
            let i = fy * FINE_X + fx;
            let d = (fine[i] - prev[i]).abs();
            cell_acc[cy * GRID + cxi] += d;
            cell_n[cy * GRID + cxi] += 1;
            let w = d as f64;
            wsum += w;
            wx += w * (2.0 * (fx as f64 + 0.5) / FINE_X as f64 - 1.0);
            wy += w * (2.0 * (fy as f64 + 0.5) / FINE_Y as f64 - 1.0);
        }
    }
    for i in 0..GRID * GRID {
        cells[i] = cell_acc[i] / cell_n[i].max(1) as f32;
    }
    let diff = cells.iter().sum::<f32>() / (GRID * GRID) as f32;
    if wsum > 1e-6 {
        (diff, (wx / wsum) as f32, (wy / wsum) as f32, wsum as f32)
    } else {
        (diff, 0.0, 0.0, 0.0)
    }
}

/// Lakaim: enemies.parquet, one row per detected box.
/// cx, cy, top in pixels relative to the screen center (+y down); w, h in pixels;
/// sw, sh: the screen size for that frame (the monitor can change midway).
struct EnemyWriter {
    det: vision::Detector,
    boxes: Vec<vision::EnemyBox>,
    writer: ArrowWriter<File>,
    schema: Arc<Schema>,
    ts: Vec<i64>,
    k: Vec<i32>,
    cx: Vec<f32>,
    cy: Vec<f32>,
    w: Vec<f32>,
    h: Vec<f32>,
    top: Vec<f32>,
    cells: Vec<i32>,
    sw: Vec<i32>,
    sh: Vec<i32>,
    frames_with: u64,
    total: u64,
}

impl EnemyWriter {
    fn new(color: vision::EnemyColor, path: &PathBuf) -> Result<Self> {
        let schema = Arc::new(Schema::new(vec![
            Field::new("ts_qpc", DataType::Int64, false),
            Field::new("k", DataType::Int32, false),
            Field::new("cx", DataType::Float32, false),
            Field::new("cy", DataType::Float32, false),
            Field::new("w", DataType::Float32, false),
            Field::new("h", DataType::Float32, false),
            Field::new("top", DataType::Float32, false),
            Field::new("cells", DataType::Int32, false),
            Field::new("sw", DataType::Int32, false),
            Field::new("sh", DataType::Int32, false),
        ]));
        let props = WriterProperties::builder()
            .set_compression(Compression::ZSTD(ZstdLevel::default()))
            .build();
        Ok(Self {
            det: vision::Detector::new(vision::DetectParams { color, ..Default::default() }),
            boxes: Vec::new(),
            writer: ArrowWriter::try_new(File::create(path)?, schema.clone(), Some(props))?,
            schema,
            ts: Vec::new(),
            k: Vec::new(),
            cx: Vec::new(),
            cy: Vec::new(),
            w: Vec::new(),
            h: Vec::new(),
            top: Vec::new(),
            cells: Vec::new(),
            sw: Vec::new(),
            sh: Vec::new(),
            frames_with: 0,
            total: 0,
        })
    }

    fn push_frame(&mut self, ts: i64, sw: u32, sh: u32) {
        if !self.boxes.is_empty() {
            self.frames_with += 1;
        }
        for (i, b) in self.boxes.iter().enumerate() {
            self.ts.push(ts);
            self.k.push(i as i32);
            self.cx.push(b.cx);
            self.cy.push(b.cy);
            self.w.push(b.w);
            self.h.push(b.h);
            self.top.push(b.top);
            self.cells.push(b.cells as i32);
            self.sw.push(sw as i32);
            self.sh.push(sh as i32);
            self.total += 1;
        }
    }

    fn flush(&mut self) -> Result<()> {
        if self.ts.is_empty() {
            return Ok(());
        }
        let cols: Vec<Arc<dyn arrow_array::Array>> = vec![
            Arc::new(Int64Array::from(std::mem::take(&mut self.ts))),
            Arc::new(Int32Array::from(std::mem::take(&mut self.k))),
            Arc::new(Float32Array::from(std::mem::take(&mut self.cx))),
            Arc::new(Float32Array::from(std::mem::take(&mut self.cy))),
            Arc::new(Float32Array::from(std::mem::take(&mut self.w))),
            Arc::new(Float32Array::from(std::mem::take(&mut self.h))),
            Arc::new(Float32Array::from(std::mem::take(&mut self.top))),
            Arc::new(Int32Array::from(std::mem::take(&mut self.cells))),
            Arc::new(Int32Array::from(std::mem::take(&mut self.sw))),
            Arc::new(Int32Array::from(std::mem::take(&mut self.sh))),
        ];
        self.writer.write(&RecordBatch::try_new(self.schema.clone(), cols)?)?;
        Ok(())
    }
}

/// The monitor of the foreground window, IF it covers the whole monitor (a
/// game in fullscreen or borderless window). A regular window (Discord, a
/// maximized browser) does not pull the capture to its monitor.
fn fullscreen_foreground_monitor() -> Option<isize> {
    use windows_sys::Win32::Foundation::RECT;
    use windows_sys::Win32::Graphics::Gdi::{GetMonitorInfoW, MonitorFromWindow, MONITORINFO, MONITOR_DEFAULTTONULL};
    use windows_sys::Win32::UI::WindowsAndMessaging::{GetForegroundWindow, GetWindowRect};
    unsafe {
        let hwnd = GetForegroundWindow();
        if hwnd.is_null() {
            return None;
        }
        let mut r: RECT = std::mem::zeroed();
        if GetWindowRect(hwnd, &mut r) == 0 {
            return None;
        }
        let mon = MonitorFromWindow(hwnd, MONITOR_DEFAULTTONULL);
        if mon.is_null() {
            return None;
        }
        let mut mi: MONITORINFO = std::mem::zeroed();
        mi.cbSize = std::mem::size_of::<MONITORINFO>() as u32;
        if GetMonitorInfoW(mon, &mut mi) == 0 {
            return None;
        }
        let m = mi.rcMonitor;
        let covers = r.left <= m.left && r.top <= m.top && r.right >= m.right && r.bottom >= m.bottom;
        covers.then_some(mon as isize)
    }
}

fn output_name(desc: &DXGI_OUTPUT_DESC) -> String {
    let n = desc.DeviceName.iter().position(|&c| c == 0).unwrap_or(desc.DeviceName.len());
    String::from_utf16_lossy(&desc.DeviceName[..n])
}

/// A duplication open on one monitor.
struct Dup {
    device: ID3D11Device,
    context: ID3D11DeviceContext,
    dupl: IDXGIOutputDuplication,
    staging: Option<ID3D11Texture2D>,
    width: u32,
    height: u32,
    monitor: isize,
    name: String,
}

impl Dup {
    /// Opens the duplication on monitor `want` (HMONITOR); without it, on the primary one.
    fn open(want: Option<isize>) -> Result<Dup> {
        let factory: IDXGIFactory1 = unsafe { CreateDXGIFactory1() }.context("CreateDXGIFactory1")?;
        let mut outputs: Vec<(IDXGIAdapter1, IDXGIOutput, DXGI_OUTPUT_DESC)> = Vec::new();
        let mut ai = 0;
        while let Ok(adapter) = unsafe { factory.EnumAdapters1(ai) } {
            let mut oi = 0;
            while let Ok(output) = unsafe { adapter.EnumOutputs(oi) } {
                if let Ok(desc) = unsafe { output.GetDesc() } {
                    if desc.AttachedToDesktop.as_bool() {
                        outputs.push((adapter.clone(), output, desc));
                    }
                }
                oi += 1;
            }
            ai += 1;
        }
        let pick = want
            .and_then(|m| outputs.iter().position(|(_, _, d)| d.Monitor.0 as isize == m))
            .or_else(|| outputs.iter().position(|(_, _, d)| d.DesktopCoordinates.left == 0 && d.DesktopCoordinates.top == 0))
            .or(if outputs.is_empty() { None } else { Some(0) })
            .context("no monitor attached to the desktop")?;
        let (adapter1, output, desc) = outputs.swap_remove(pick);
        let adapter: IDXGIAdapter = adapter1.cast().context("cast IDXGIAdapter")?;

        let mut device: Option<ID3D11Device> = None;
        let mut context: Option<ID3D11DeviceContext> = None;
        unsafe {
            D3D11CreateDevice(
                &adapter,
                D3D_DRIVER_TYPE_UNKNOWN,
                windows::Win32::Foundation::HMODULE::default(),
                D3D11_CREATE_DEVICE_FLAG(0),
                None,
                D3D11_SDK_VERSION,
                Some(&mut device),
                Some(&mut D3D_FEATURE_LEVEL::default()),
                Some(&mut context),
            )
            .context("D3D11CreateDevice")?;
        }
        let device = device.context("no D3D11 device")?;
        let context = context.context("no D3D11 context")?;
        let output1: IDXGIOutput1 = output.cast().context("cast IDXGIOutput1")?;
        let dupl = unsafe { output1.DuplicateOutput(&device) }
            .context("DuplicateOutput (exclusive fullscreen, UAC screen or another app capturing?)")?;
        let dd = unsafe { dupl.GetDesc() };
        Ok(Dup {
            device,
            context,
            dupl,
            staging: None,
            width: dd.ModeDesc.Width,
            height: dd.ModeDesc.Height,
            monitor: desc.Monitor.0 as isize,
            name: output_name(&desc),
        })
    }
}

#[derive(Default)]
struct Health {
    access_lost: u64,
    reopens: u64,
    monitor_switches: u64,
    open_failures: u64,
    lost: Duration,
    last_error: Option<String>,
    outputs: Vec<String>,
}

impl Health {
    fn error(&mut self, live: &ScreenLive, msg: String) {
        eprintln!("[screen] {msg}");
        *live.last_error.lock().unwrap() = Some(msg.clone());
        self.last_error = Some(msg);
    }
}

fn capture_loop(
    out_path: PathBuf,
    enemies: Option<(vision::EnemyColor, PathBuf)>,
    debug_dir: Option<PathBuf>,
    stop: Arc<AtomicBool>,
    live: Arc<ScreenLive>,
    ready: std::sync::mpsc::Sender<Result<Option<String>>>,
) -> Result<ScreenStats> {
    let mut ready = Some(ready);
    // ---- parquet writers (before opening the screen: an error here is fatal) --
    let setup = (|| -> Result<_> {
        let mut fields = vec![
            Field::new("ts_qpc", DataType::Int64, false),
            Field::new("diff", DataType::Float32, false),
            Field::new("lum", DataType::Float32, false),
        ];
        for i in 0..GRID * GRID {
            fields.push(Field::new(format!("c{i}"), DataType::Float32, false));
        }
        // centroid of the visual change (target position in normalized ROI)
        fields.push(Field::new("cx", DataType::Float32, false));
        fields.push(Field::new("cy", DataType::Float32, false));
        fields.push(Field::new("cw", DataType::Float32, false));
        let schema = Arc::new(Schema::new(fields));
        let props = WriterProperties::builder()
            .set_compression(Compression::ZSTD(ZstdLevel::default()))
            .build();
        let writer = ArrowWriter::try_new(File::create(&out_path)?, schema.clone(), Some(props))?;
        let enemy_w = match &enemies {
            Some((color, path)) => Some(EnemyWriter::new(*color, path)?),
            None => None,
        };
        Ok((schema, writer, enemy_w))
    })();
    let (schema, mut writer, mut enemy_w) = match setup {
        Ok(v) => v,
        Err(e) => {
            if let Some(r) = ready.take() {
                let _ = r.send(Err(anyhow!("{e:#}")));
            }
            return Err(e);
        }
    };

    let mut ts_col: Vec<i64> = Vec::new();
    let mut diff_col: Vec<f32> = Vec::new();
    let mut lum_col: Vec<f32> = Vec::new();
    let mut cell_cols: Vec<Vec<f32>> = vec![Vec::new(); GRID * GRID];
    let mut cx_col: Vec<f32> = Vec::new();
    let mut cy_col: Vec<f32> = Vec::new();
    let mut cw_col: Vec<f32> = Vec::new();

    let mut fine_cur = vec![0f32; FINE_X * FINE_Y];
    let mut fine_prev = vec![0f32; FINE_X * FINE_Y];
    let mut cells = [0f32; GRID * GRID];
    let mut have_prev = false;
    let mut first_ts: Option<i64> = None;
    let mut last_ts: i64 = 0;
    let mut total: u64 = 0;
    let mut hue_hist = [0u64; vision::HUE_BINS];
    let mut hue_frames: u64 = 0;

    let flush = |writer: &mut ArrowWriter<File>,
                 ts: &mut Vec<i64>,
                 diff: &mut Vec<f32>,
                 lum: &mut Vec<f32>,
                 cells: &mut Vec<Vec<f32>>,
                 cx: &mut Vec<f32>,
                 cy: &mut Vec<f32>,
                 cw: &mut Vec<f32>|
     -> Result<()> {
        if ts.is_empty() {
            return Ok(());
        }
        let mut cols: Vec<std::sync::Arc<dyn arrow_array::Array>> = vec![
            Arc::new(Int64Array::from(std::mem::take(ts))),
            Arc::new(Float32Array::from(std::mem::take(diff))),
            Arc::new(Float32Array::from(std::mem::take(lum))),
        ];
        for c in cells.iter_mut() {
            cols.push(Arc::new(Float32Array::from(std::mem::take(c))));
        }
        cols.push(Arc::new(Float32Array::from(std::mem::take(cx))));
        cols.push(Arc::new(Float32Array::from(std::mem::take(cy))));
        cols.push(Arc::new(Float32Array::from(std::mem::take(cw))));
        writer.write(&RecordBatch::try_new(schema.clone(), cols)?)?;
        Ok(())
    };

    // Only for testing the reopen without a game: drops the duplication every N s.
    let drop_every = std::env::var("LAKAIM_SCREEN_DROP_EVERY_S")
        .ok()
        .and_then(|s| s.parse::<f64>().ok())
        .filter(|s| *s > 0.0)
        .map(Duration::from_secs_f64);

    let mut health = Health::default();
    let mut dup: Option<Dup> = None;
    let mut want = fullscreen_foreground_monitor();
    let mut retry_at = Instant::now();
    let mut lost_at: Option<Instant> = Some(Instant::now());
    let mut opened_at = Instant::now();
    let mut followed_at = Instant::now();
    let (mut width, mut height) = (0u32, 0u32);

    // debug frames: only with enemy detection, one every debug::EVERY_MS
    let debug = match (debug_dir, enemies.as_ref().map(|(c, _)| *c)) {
        (Some(dir), Some(color)) => match std::fs::create_dir_all(&dir) {
            Ok(()) => Some((dir, color)),
            Err(e) => {
                eprintln!("[screen] no debug frames: {e}");
                None
            }
        },
        _ => None,
    };
    let mut debug_next = Instant::now();
    let debug_roi = vision::DetectParams::default().roi;

    // ---- loop ---------------------------------------------------------------
    while !stop.load(Ordering::Relaxed) {
        // (re)open the duplication
        if dup.is_none() {
            if Instant::now() < retry_at {
                std::thread::sleep(Duration::from_millis(20));
                continue;
            }
            match Dup::open(want) {
                Ok(d) => {
                    if ready.is_none() {
                        health.reopens += 1;
                        live.reopens.store(health.reopens, Ordering::Relaxed);
                        eprintln!("[screen] capture reopened on {} ({}x{})", d.name, d.width, d.height);
                    }
                    if let Some(r) = ready.take() {
                        let _ = r.send(Ok(None));
                    }
                    if let Some(t) = lost_at.take() {
                        health.lost += t.elapsed();
                    }
                    let tag = format!("{} {}x{}", d.name, d.width, d.height);
                    if !health.outputs.contains(&tag) {
                        health.outputs.push(tag);
                    }
                    (width, height) = (d.width, d.height);
                    have_prev = false; // different screen: the previous frame's delta is not valid
                    live.capturing.store(true, Ordering::Relaxed);
                    opened_at = Instant::now();
                    dup = Some(d);
                }
                Err(e) => {
                    health.open_failures += 1;
                    let msg = format!("{e:#}");
                    if let Some(r) = ready.take() {
                        // not fatal: the mouse keeps recording and the screen keeps retrying
                        let _ = r.send(Ok(Some(format!("screen capture unavailable for now: {msg}"))));
                    }
                    health.error(&live, msg);
                    retry_at = Instant::now() + RETRY;
                    continue;
                }
            }
        }

        // follow the game: if the foreground fullscreen window is on another monitor, switch
        if followed_at.elapsed() >= FOLLOW_EVERY {
            followed_at = Instant::now();
            let cur = dup.as_ref().map(|d| d.monitor);
            if let Some(m) = fullscreen_foreground_monitor() {
                // `want` is already m: the open landed on another monitor (m is not a
                // DXGI output); insisting would switch monitors every second
                if Some(m) != cur && Some(m) != want {
                    want = Some(m);
                    health.monitor_switches += 1;
                    eprintln!("[screen] the game is on another monitor: switching the capture");
                    dup = None;
                    lost_at = Some(Instant::now());
                    live.capturing.store(false, Ordering::Relaxed);
                    continue;
                }
            }
        }
        if let Some(every) = drop_every {
            if opened_at.elapsed() >= every {
                health.access_lost += 1;
                eprintln!("[screen] LAKAIM_SCREEN_DROP_EVERY_S: simulating ACCESS_LOST");
                dup = None;
                lost_at = Some(Instant::now());
                live.capturing.store(false, Ordering::Relaxed);
                continue;
            }
        }

        let d = dup.as_mut().unwrap();
        let mut info = DXGI_OUTDUPL_FRAME_INFO::default();
        let mut resource: Option<IDXGIResource> = None;
        let acq = unsafe { d.dupl.AcquireNextFrame(16, &mut info, &mut resource) };
        match acq {
            Err(e) if e.code() == DXGI_ERROR_WAIT_TIMEOUT => continue,
            Err(e) => {
                if e.code() == DXGI_ERROR_ACCESS_LOST {
                    health.access_lost += 1;
                    eprintln!("[screen] Windows dropped the duplication (display mode change); reopening");
                } else {
                    health.error(&live, format!("AcquireNextFrame: {e}"));
                    retry_at = Instant::now() + RETRY;
                }
                dup = None;
                lost_at = Some(Instant::now());
                live.capturing.store(false, Ordering::Relaxed);
                continue;
            }
            Ok(()) => {}
        }

        // frames without an image update (cursor only) have LastPresentTime == 0
        if info.LastPresentTime == 0 {
            unsafe { d.dupl.ReleaseFrame().ok() };
            continue;
        }
        let ts = info.LastPresentTime;
        let census = enemy_w.is_some() && total % CENSUS_EVERY == 0;

        let ok = (|| -> Result<()> {
            let res = resource.as_ref().context("no resource")?;
            let tex: ID3D11Texture2D = res.cast()?;
            if d.staging.is_none() {
                let mut desc = D3D11_TEXTURE2D_DESC::default();
                unsafe { tex.GetDesc(&mut desc) };
                desc.Usage = D3D11_USAGE_STAGING;
                desc.BindFlags = 0;
                desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ.0 as u32;
                desc.MiscFlags = 0;
                let mut st: Option<ID3D11Texture2D> = None;
                unsafe { d.device.CreateTexture2D(&desc, None, Some(&mut st)) }?;
                d.staging = st;
            }
            let st = d.staging.as_ref().unwrap();
            unsafe { d.context.CopyResource(st, &tex) };
            let mut mapped = D3D11_MAPPED_SUBRESOURCE::default();
            unsafe { d.context.Map(st, 0, D3D11_MAP_READ, 0, Some(&mut mapped)) }?;
            let (pitch, w, h) = (mapped.RowPitch as usize, d.width as usize, d.height as usize);
            sample_fine(mapped.pData as *const u8, pitch, w, h, &mut fine_cur);
            if let Some(ew) = enemy_w.as_mut() {
                // the mapped frame has RowPitch * height valid bytes
                unsafe {
                    let (det, boxes) = (&mut ew.det, &mut ew.boxes);
                    det.detect_raw(mapped.pData as *const u8, pitch, w, h, boxes);
                    if census {
                        let frame = std::slice::from_raw_parts(mapped.pData as *const u8, pitch * h);
                        vision::hue_census(frame, pitch, w, h, 0.8, 6, &mut hue_hist);
                    }
                    if let Some((dir, color)) = debug.as_ref() {
                        if Instant::now() >= debug_next {
                            debug_next = Instant::now() + Duration::from_millis(crate::debug::EVERY_MS);
                            let frame = std::slice::from_raw_parts(mapped.pData as *const u8, pitch * h);
                            // named by the frame's QPC timestamp, the same clock as the boxes
                            let path = dir.join(format!("{ts}.png"));
                            if let Err(e) = crate::debug::write_png(&path, frame, pitch, w, h, *color, debug_roi, &ew.boxes) {
                                eprintln!("[screen] debug frame: {e:#}");
                            }
                        }
                    }
                }
            }
            unsafe { d.context.Unmap(st, 0) };
            Ok(())
        })();
        unsafe { d.dupl.ReleaseFrame().ok() };
        if let Err(e) = ok {
            health.error(&live, format!("reading the frame: {e:#}"));
            dup = None;
            lost_at = Some(Instant::now());
            retry_at = Instant::now() + RETRY;
            live.capturing.store(false, Ordering::Relaxed);
            continue;
        }
        if census {
            hue_frames += 1;
        }

        let lum = fine_cur.iter().sum::<f32>() / fine_cur.len() as f32;
        let (diff, ccx, ccy, ccw) = if have_prev {
            derive(&fine_cur, &fine_prev, &mut cells)
        } else {
            cells = [0f32; GRID * GRID];
            (0.0, 0.0, 0.0, 0.0)
        };

        ts_col.push(ts);
        diff_col.push(diff);
        lum_col.push(lum);
        for i in 0..GRID * GRID {
            cell_cols[i].push(cells[i]);
        }
        cx_col.push(ccx);
        cy_col.push(ccy);
        cw_col.push(ccw);
        if let Some(ew) = enemy_w.as_mut() {
            ew.push_frame(ts, width, height);
            live.enemy_frames.store(ew.frames_with, Ordering::Relaxed);
            live.enemy_boxes.store(ew.total, Ordering::Relaxed);
            if ew.ts.len() >= 30_000 {
                ew.flush()?;
            }
        }

        std::mem::swap(&mut fine_prev, &mut fine_cur);
        have_prev = true;
        first_ts.get_or_insert(ts);
        last_ts = ts;
        total += 1;
        live.frames.store(total, Ordering::Relaxed);
        live.last_frame_qpc.store(ts, Ordering::Relaxed);

        if ts_col.len() >= 30_000 {
            flush(&mut writer, &mut ts_col, &mut diff_col, &mut lum_col, &mut cell_cols,
                  &mut cx_col, &mut cy_col, &mut cw_col)?;
        }
    }
    if let Some(r) = ready.take() {
        let _ = r.send(Ok(None));
    }
    if let Some(t) = lost_at.take() {
        health.lost += t.elapsed();
    }

    flush(&mut writer, &mut ts_col, &mut diff_col, &mut lum_col, &mut cell_cols,
          &mut cx_col, &mut cy_col, &mut cw_col)?;
    writer.close()?;
    let (enemy_frames, enemy_boxes) = match enemy_w {
        Some(mut ew) => {
            ew.flush()?;
            let counts = (ew.frames_with, ew.total);
            ew.writer.close()?;
            counts
        }
        None => (0, 0),
    };

    let freq = crate::qpc_frequency() as f64;
    let duration = match first_ts {
        Some(f) if last_ts > f => (last_ts - f) as f64 / freq,
        _ => 0.0,
    };
    Ok(ScreenStats {
        frames: total,
        duration_s: duration,
        mean_fps: if duration > 0.0 { (total.saturating_sub(1)) as f64 / duration } else { 0.0 },
        width,
        height,
        enemy_frames,
        enemy_boxes,
        access_lost: health.access_lost,
        reopens: health.reopens,
        monitor_switches: health.monitor_switches,
        open_failures: health.open_failures,
        lost_s: health.lost.as_secs_f64(),
        last_error: health.last_error,
        outputs: health.outputs,
        hue_hist: hue_hist.to_vec(),
        hue_frames,
        enemy_hue_range: enemies.as_ref().map(|(c, _)| c.hue_range()),
    })
}
