//! Captura de tela via DXGI Desktop Duplication.
//!
//! Ponto-chave do design: `DXGI_OUTDUPL_FRAME_INFO.LastPresentTime` vem em
//! unidades de QueryPerformanceCounter — a MESMA base de tempo do Raw Input.
//! Sincronização mouse↔tela dissolvida por construção.
//!
//! Não gravamos vídeo: por frame, reduzimos uma ROI central a uma grade 3×3 de
//! luminância média e escrevemos em screen.parquet o delta absoluto por célula
//! + o delta global. O sensor Python detecta eventos visuais (spawn de alvo,
//! kill-pop) offline nesse sinal. Leve em disco (~KB/min), zero ffmpeg.
//!
//! A duplicação CAI em toda troca de modo de tela (o jogo abrindo em tela
//! cheia, alt-tab, troca de resolução, UAC): o Windows devolve
//! DXGI_ERROR_ACCESS_LOST. A primeira partida real de Valorant (25/11/2026)
//! perdeu tudo por isso: a captura desistia no primeiro ACCESS_LOST, aos 4,7 s
//! de 303 s. Agora a duplicação é REABERTA (a cada 250 ms até voltar) e segue o
//! monitor da janela em tela cheia que está em primeiro plano (o jogo), não o
//! "monitor 0". O tempo sem tela vai para screen_stats.json (lost_s).
//!
//! Limitação: a tela cheia EXCLUSIVA pode não entregar quadros ao Desktop
//! Duplication — jogue em janela sem borda (como para o OBS Display Capture).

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

const GRID: usize = 3; // 3x3 células na ROI central (agregadas da grade fina)
const ROI_FRACTION: f32 = 0.6; // 60% central da tela (onde o jogo acontece)
// Grade FINA interna: base do centroide de mudança (posição do alvo).
// 48x27 = mesma proporção 16:9; não é armazenada — só cx/cy/cw derivados.
const FINE_X: usize = 48;
const FINE_Y: usize = 27;
/// espera entre tentativas de reabrir a duplicação
const RETRY: Duration = Duration::from_millis(250);
/// de quanto em quanto tempo conferimos se o jogo foi para outro monitor
const FOLLOW_EVERY: Duration = Duration::from_secs(1);
/// o censo de cor roda num quadro a cada N (barato, mas não precisa de todos)
const CENSUS_EVERY: u64 = 15;

#[derive(Debug, Clone, Serialize)]
pub struct ScreenStats {
    pub frames: u64,
    pub duration_s: f64,
    pub mean_fps: f64,
    /// dimensões do último monitor capturado
    pub width: u32,
    pub height: u32,
    /// Lakaim: quadros com pelo menos um inimigo detectado, e o total de caixas.
    pub enemy_frames: u64,
    pub enemy_boxes: u64,
    /// quantas vezes o Windows derrubou a duplicação (troca de modo, alt-tab, UAC)
    pub access_lost: u64,
    /// quantas vezes ela foi reaberta (depois de cair ou de trocar de monitor)
    pub reopens: u64,
    /// trocas de monitor seguindo a janela em tela cheia em primeiro plano
    pub monitor_switches: u64,
    /// tentativas de abrir a duplicação que falharam
    pub open_failures: u64,
    /// segundos SEM captura de tela (entre cair e voltar)
    pub lost_s: f64,
    pub last_error: Option<String>,
    /// os monitores capturados: "\\.\DISPLAY1 1920x1080"
    pub outputs: Vec<String>,
    /// censo de cor: pixels de cor viva (s, v >= 0,45) por faixa de 10° de matiz,
    /// na área central, em `hue_frames` quadros. Calibra a cor do contorno sem vídeo.
    pub hue_hist: Vec<u64>,
    pub hue_frames: u64,
    /// a faixa de matiz aceita para a cor escolhida, em graus
    pub enemy_hue_range: Option<(f32, f32)>,
}

/// Estado ao vivo da captura de tela, para o /status do gravador.
#[derive(Default)]
pub struct ScreenLive {
    pub frames: AtomicU64,
    pub enemy_frames: AtomicU64,
    pub enemy_boxes: AtomicU64,
    pub capturing: AtomicBool,
    pub reopens: AtomicU64,
    /// QPC do último quadro (0 = nenhum ainda)
    pub last_frame_qpc: AtomicI64,
    pub last_error: Mutex<Option<String>>,
}

pub struct ScreenCapture {
    thread: JoinHandle<Result<ScreenStats>>,
    stop: Arc<AtomicBool>,
    live: Arc<ScreenLive>,
}

impl ScreenCapture {
    /// `enemies`: Lakaim — cor do contorno e o caminho do enemies.parquet.
    /// Devolve também um aviso se a PRIMEIRA abertura falhou (ela segue tentando).
    pub fn start(out_path: PathBuf, enemies: Option<(vision::EnemyColor, PathBuf)>) -> Result<(ScreenCapture, Option<String>)> {
        let stop = Arc::new(AtomicBool::new(false));
        let live = Arc::new(ScreenLive::default());
        let (tx_ready, rx_ready) = std::sync::mpsc::channel::<Result<Option<String>>>();
        let stop2 = stop.clone();
        let live2 = live.clone();
        let thread = std::thread::Builder::new()
            .name("lakaim-screen".into())
            .spawn(move || capture_loop(out_path, enemies, stop2, live2, tx_ready))?;
        let warning = rx_ready
            .recv()
            .map_err(|_| anyhow!("thread de tela morreu na inicialização"))??;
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
            .map_err(|_| anyhow!("panic na thread de tela"))?
    }
}

/// Amostra a grade FINA de luminância da ROI central de um frame BGRA mapeado.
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
            // BGRA -> luma aproximada (B+2G+R)/4, inteiro e rápido
            let (b, g, r) = unsafe { (*p as u32, *p.add(1) as u32, *p.add(2) as u32) };
            out[fy * FINE_X + fx] = ((b + 2 * g + r) / 4) as f32;
        }
    }
}

/// Deriva da grade fina: células 3x3 (média), e centroide de |delta| em
/// coordenadas normalizadas da ROI: cx,cy ∈ [-1,1], +x direita, +y PARA BAIXO
/// (convenção de tela; o sensor Python inverte y ao casar com a cinemática).
/// cw = massa total de mudança (para o Python filtrar frames sem sinal).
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

/// Lakaim: o enemies.parquet, uma linha por caixa detectada.
/// cx, cy, top em pixels relativos ao centro da tela (+y para baixo); w, h em pixels;
/// sw, sh: o tamanho da tela daquele quadro (o monitor pode mudar no meio).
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

/// O monitor da janela em primeiro plano, SE ela cobre o monitor inteiro (um
/// jogo em tela cheia ou janela sem borda). Uma janela comum (o Discord, o
/// navegador maximizado) não puxa a captura para o monitor dela.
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

/// Uma duplicação aberta num monitor.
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
    /// Abre a duplicação no monitor `want` (HMONITOR); sem ele, no principal.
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
            .context("nenhum monitor ligado à área de trabalho")?;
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
        let device = device.context("sem device D3D11")?;
        let context = context.context("sem context D3D11")?;
        let output1: IDXGIOutput1 = output.cast().context("cast IDXGIOutput1")?;
        let dupl = unsafe { output1.DuplicateOutput(&device) }
            .context("DuplicateOutput (tela cheia exclusiva, tela de UAC ou outro app capturando?)")?;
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
    stop: Arc<AtomicBool>,
    live: Arc<ScreenLive>,
    ready: std::sync::mpsc::Sender<Result<Option<String>>>,
) -> Result<ScreenStats> {
    let mut ready = Some(ready);
    // ---- writers parquet (antes de abrir a tela: um erro aqui é fatal) --------
    let setup = (|| -> Result<_> {
        let mut fields = vec![
            Field::new("ts_qpc", DataType::Int64, false),
            Field::new("diff", DataType::Float32, false),
            Field::new("lum", DataType::Float32, false),
        ];
        for i in 0..GRID * GRID {
            fields.push(Field::new(format!("c{i}"), DataType::Float32, false));
        }
        // centroide da mudança visual (posição do alvo em ROI normalizada)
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

    // Só para testar a reabertura sem um jogo: derruba a duplicação a cada N s.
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

    // ---- loop ---------------------------------------------------------------
    while !stop.load(Ordering::Relaxed) {
        // (re)abre a duplicação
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
                        eprintln!("[screen] captura reaberta em {} ({}x{})", d.name, d.width, d.height);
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
                    have_prev = false; // outra tela: o delta do quadro anterior não vale
                    live.capturing.store(true, Ordering::Relaxed);
                    opened_at = Instant::now();
                    dup = Some(d);
                }
                Err(e) => {
                    health.open_failures += 1;
                    let msg = format!("{e:#}");
                    if let Some(r) = ready.take() {
                        // não é fatal: o mouse grava e a tela segue tentando
                        let _ = r.send(Ok(Some(format!("captura de tela indisponível por enquanto: {msg}"))));
                    }
                    health.error(&live, msg);
                    retry_at = Instant::now() + RETRY;
                    continue;
                }
            }
        }

        // segue o jogo: se a janela em tela cheia em primeiro plano está noutro monitor, troca
        if followed_at.elapsed() >= FOLLOW_EVERY {
            followed_at = Instant::now();
            let cur = dup.as_ref().map(|d| d.monitor);
            if let Some(m) = fullscreen_foreground_monitor() {
                // `want` já é m: a abertura caiu noutro monitor (m não é uma saída
                // DXGI); insistir trocaria de monitor a cada segundo
                if Some(m) != cur && Some(m) != want {
                    want = Some(m);
                    health.monitor_switches += 1;
                    eprintln!("[screen] o jogo está noutro monitor: trocando a captura");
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
                eprintln!("[screen] LAKAIM_SCREEN_DROP_EVERY_S: simulando ACCESS_LOST");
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
                    eprintln!("[screen] o Windows derrubou a duplicação (troca de modo de tela); reabrindo");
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

        // frames sem update de imagem (só cursor) têm LastPresentTime == 0
        if info.LastPresentTime == 0 {
            unsafe { d.dupl.ReleaseFrame().ok() };
            continue;
        }
        let ts = info.LastPresentTime;
        let census = enemy_w.is_some() && total % CENSUS_EVERY == 0;

        let ok = (|| -> Result<()> {
            let res = resource.as_ref().context("sem resource")?;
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
                // o quadro mapeado tem RowPitch * height bytes válidos
                unsafe {
                    let (det, boxes) = (&mut ew.det, &mut ew.boxes);
                    det.detect_raw(mapped.pData as *const u8, pitch, w, h, boxes);
                    if census {
                        let frame = std::slice::from_raw_parts(mapped.pData as *const u8, pitch * h);
                        vision::hue_census(frame, pitch, w, h, 0.8, 6, &mut hue_hist);
                    }
                }
            }
            unsafe { d.context.Unmap(st, 0) };
            Ok(())
        })();
        unsafe { d.dupl.ReleaseFrame().ok() };
        if let Err(e) = ok {
            health.error(&live, format!("lendo o quadro: {e:#}"));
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
