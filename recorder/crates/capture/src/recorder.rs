//! Full recording flow for a session (used by the CLI and the UI):
//! creates the directory, writes the manifest, runs the capture and, when
//! finishing, writes statistics and copies the new KovaaK's CSVs.

use crate::{qpc_frequency, qpc_now, Capture, CaptureStats, LiveCounters};
use anyhow::Result;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Default)]
pub struct RecordParams {
    pub dpi: Option<f64>,
    pub sens: Option<f64>,
    pub sens_scale: String,
    pub notes: Option<String>,
    /// Capture the screen (DXGI) for reaction time. Requires the game in borderless.
    pub screen: bool,
    /// "kovaaks" (default) or "valorant": names the session and the manifest.
    pub game: String,
    /// Lakaim: detect enemies by outline color (enemies.parquet). Requires `screen`.
    pub enemies: Option<vision::EnemyColor>,
    /// The game's horizontal FOV (Valorant: 103), so the analysis can convert pixels to degrees.
    pub fov_h: Option<f64>,
    /// Lakaim: the game's display mode at start (see session::valorant_window_mode).
    pub game_window_mode: Option<String>,
    /// Lakaim: save debug frames (what the detector saw) in <session>/debug, on this PC only.
    pub debug_frames: bool,
}

pub struct Recording {
    pub dir: PathBuf,
    pub start_wall: SystemTime,
    cap: Capture,
    screen: Option<crate::screen::ScreenCapture>,
    /// Non-fatal warning (e.g. DXGI unavailable) — shown in the UI/CLI.
    pub screen_warning: Option<String>,
}

pub fn begin(base: &Path, params: &RecordParams) -> Result<Recording> {
    std::fs::create_dir_all(base)?;
    let game = if params.game.is_empty() { "kovaaks".to_string() } else { params.game.clone() };
    let dir = session::create_session_dir(base, &game)?;

    let qpc_at_start = qpc_now();
    let unix_ns_at_start = SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos() as i64;

    let scale = if params.sens_scale.is_empty() {
        "valorant".to_string()
    } else {
        params.sens_scale.clone()
    };
    let dpc = params.sens.and_then(|s| session::deg_per_count(&scale, s));
    let cm360 = match (dpc, params.dpi) {
        (Some(d), Some(dpi)) => Some(session::cm_per_360(d, dpi)),
        _ => None,
    };

    let manifest = session::Manifest {
        schema_version: session::SCHEMA_VERSION,
        app_version: env!("CARGO_PKG_VERSION").to_string(),
        game: game.clone(),
        created_local: session::local_timestamp(),
        unix_ns_at_start,
        qpc_at_start,
        qpc_frequency: qpc_frequency(),
        dpi: params.dpi,
        sens: params.sens,
        sens_scale: Some(scale),
        cm_per_360: cm360,
        notes: params.notes.clone(),
        enemy_color: params.enemies.map(|c| format!("{c:?}").to_lowercase()),
        fov_h: params.fov_h,
        game_window_mode: params.game_window_mode.clone(),
    };
    manifest.save(&dir)?;

    let start_wall = SystemTime::now();
    let cap = Capture::start(dir.join("mouse.parquet"))?;

    // The screen is best-effort: a DXGI failure does not bring down the mouse recording.
    let (screen, screen_warning) = if params.screen {
        let enemies = params.enemies.map(|c| (c, dir.join("enemies.parquet")));
        let debug_dir = if params.debug_frames { Some(dir.join("debug")) } else { None };
        match crate::screen::ScreenCapture::start(dir.join("screen.parquet"), enemies, debug_dir) {
            Ok((s, warning)) => (Some(s), warning),
            Err(e) => (None, Some(format!("screen capture unavailable: {e:#}"))),
        }
    } else {
        (None, None)
    };

    Ok(Recording { dir, start_wall, cap, screen, screen_warning })
}

impl Recording {
    pub fn live(&self) -> Arc<LiveCounters> {
        self.cap.live()
    }

    pub fn live_screen_frames(&self) -> Option<u64> {
        self.screen.as_ref().map(|s| s.live_frames())
    }

    /// Live state of the screen capture (None = recording without screen).
    pub fn live_screen(&self) -> Option<Arc<crate::screen::ScreenLive>> {
        self.screen.as_ref().map(|s| s.live())
    }

    /// Stops the captures, writes stats and copies the KovaaK's CSVs.
    /// Returns (mouse statistics, screen frames, number of CSVs copied).
    pub fn finish(
        self,
        kovaaks_stats: Option<PathBuf>,
    ) -> Result<(CaptureStats, Option<crate::screen::ScreenStats>, usize)> {
        let screen_stats = match self.screen {
            Some(s) => match s.stop() {
                Ok(st) => {
                    std::fs::write(
                        self.dir.join("screen_stats.json"),
                        serde_json::to_string_pretty(&st)?,
                    )?;
                    Some(st)
                }
                Err(e) => {
                    eprintln!("[screen] error while finishing: {e:#}");
                    None
                }
            },
            None => None,
        };
        let stats = self.cap.stop()?;
        std::fs::write(
            self.dir.join("capture_stats.json"),
            serde_json::to_string_pretty(&stats)?,
        )?;
        let copied = match session::tools::kovaaks_stats_dir(kovaaks_stats) {
            Some(sd) => session::tools::copy_new_csvs(&sd, &self.dir, self.start_wall)?,
            None => 0,
        };
        Ok((stats, screen_stats, copied))
    }
}
