//! The aimscope session format.
//!
//! A session is a directory:
//! ```text
//! kovaaks_2026-07-01_21-30-05/
//!   manifest.json        # metadata + time base (QPC <-> wall clock)
//!   mouse.parquet        # Raw Input events stamped with QPC
//!   capture_stats.json   # capture jitter/rate statistics
//!   *.csv                # KovaaK's CSVs copied from the stats folder
//!   metrics.json         # (post-analysis, written by the Python sidecar)
//!   report.html          # (post-analysis)
//! ```
//! This format is the CONTRACT between the Rust recorder and the Python lab/sidecar.

pub mod tools;

use anyhow::{Context, Result};
use chrono::Local;
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

pub const SCHEMA_VERSION: u32 = 1;

/// Degrees per mouse count at sens = 1.0, per sensitivity scale.
pub fn deg_per_count(scale: &str, sens: f64) -> Option<f64> {
    let base = match scale.to_ascii_lowercase().as_str() {
        "valorant" => 0.07,
        "cs" | "csgo" | "cs2" | "quakecs" | "quake" | "apex" | "source" => 0.022,
        "overwatch" | "ow" => 0.0066,
        _ => return None,
    };
    Some(base * sens)
}

/// Centimeters of mousepad to turn 360 degrees.
pub fn cm_per_360(deg_per_count: f64, dpi: f64) -> f64 {
    let counts = 360.0 / deg_per_count;
    counts / dpi * 2.54
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct Manifest {
    pub schema_version: u32,
    pub app_version: String,
    pub game: String,
    pub created_local: String,
    /// Unix nanoseconds at the instant of `qpc_at_start` — the QPC <-> wall-clock anchor.
    pub unix_ns_at_start: i64,
    pub qpc_at_start: i64,
    pub qpc_frequency: i64,
    pub dpi: Option<f64>,
    pub sens: Option<f64>,
    pub sens_scale: Option<String>,
    pub cm_per_360: Option<f64>,
    pub notes: Option<String>,
    /// Lakaim: outline color of the detected enemies (enemies.parquet).
    #[serde(default)]
    pub enemy_color: Option<String>,
    /// Lakaim: the game's horizontal FOV, to convert pixels to degrees.
    #[serde(default)]
    pub fov_h: Option<f64>,
    /// Lakaim: the game's display mode at start ("fullscreen", "borderless",
    /// "windowed"), read from Valorant's local settings.
    #[serde(default)]
    pub game_window_mode: Option<String>,
}

impl Manifest {
    pub fn save(&self, session_dir: &Path) -> Result<()> {
        let path = session_dir.join("manifest.json");
        let json = serde_json::to_string_pretty(self)?;
        std::fs::write(&path, json)
            .with_context(|| format!("writing {}", path.display()))?;
        Ok(())
    }

    pub fn load(session_dir: &Path) -> Result<Self> {
        let path = session_dir.join("manifest.json");
        let data = std::fs::read_to_string(&path)
            .with_context(|| format!("reading {}", path.display()))?;
        Ok(serde_json::from_str(&data)?)
    }
}

/// Valorant's display mode, read from the most recent GameUserSettings.ini in
/// %LOCALAPPDATA%\VALORANT\Saved\Config (file read only; the game process is
/// never touched). In Unreal: 0 = exclusive fullscreen, 1 = borderless window,
/// 2 = windowed. Returns (mode, file path).
pub fn valorant_window_mode() -> Option<(String, PathBuf)> {
    let base = PathBuf::from(std::env::var_os("LOCALAPPDATA")?).join("VALORANT").join("Saved").join("Config");
    let mut best: Option<(std::time::SystemTime, PathBuf)> = None;
    // Config\WindowsClient (machine-wide) and Config\<account>\WindowsClient (per account)
    let dirs = std::iter::once(base.clone()).chain(std::fs::read_dir(&base).ok()?.flatten().map(|e| e.path()));
    for dir in dirs {
        let ini = dir.join("WindowsClient").join("GameUserSettings.ini");
        if let Ok(t) = std::fs::metadata(&ini).and_then(|m| m.modified()) {
            if best.as_ref().map_or(true, |(bt, _)| t > *bt) {
                best = Some((t, ini));
            }
        }
    }
    let (_, ini) = best?;
    let text = std::fs::read_to_string(&ini).ok()?;
    let value = |key: &str| {
        text.lines()
            .find_map(|l| l.trim().strip_prefix(key).and_then(|r| r.strip_prefix('=')).map(|v| v.trim().to_string()))
    };
    let mode = value("LastConfirmedFullscreenMode").or_else(|| value("PreferredFullscreenMode"))?;
    let name = match mode.as_str() {
        "0" => "fullscreen",
        "1" => "borderless",
        "2" => "windowed",
        _ => return None,
    };
    Some((name.to_string(), ini))
}

/// The player's active Valorant crosshair profile, read from the game's own settings
/// cache (file read only; the game process is never touched): the account in
/// Config\WindowsClient\RiotLocalMachine.ini (`LastKnownUser`), then that account's
/// `<puuid>-<region>\Windows\RiotUserSettings.ini`, key
/// `EAresStringSettingName::SavedCrosshairProfileData` (escaped JSON
/// `{currentProfile, profiles[]}`). Falls back to the most recently written account.
/// The authoritative copy is on Riot's servers; this cache is what the game last saw here.
pub fn valorant_crosshair_profile() -> Option<serde_json::Value> {
    let base = PathBuf::from(std::env::var_os("LOCALAPPDATA")?).join("VALORANT").join("Saved").join("Config");
    let user = std::fs::read_to_string(base.join("WindowsClient").join("RiotLocalMachine.ini"))
        .ok()
        .and_then(|t| {
            t.lines().find_map(|l| l.trim().strip_prefix("LastKnownUser=").map(|v| v.trim().to_lowercase()))
        });
    let mut found: Vec<(std::time::SystemTime, bool, PathBuf)> = Vec::new();
    for e in std::fs::read_dir(&base).ok()?.flatten() {
        let ini = e.path().join("Windows").join("RiotUserSettings.ini");
        if let Ok(t) = std::fs::metadata(&ini).and_then(|m| m.modified()) {
            let name = e.file_name().to_string_lossy().to_lowercase();
            let mine = user.as_deref().map_or(false, |u| !u.is_empty() && name.starts_with(u));
            found.push((t, mine, ini));
        }
    }
    // the logged-in account first, then the newest file
    found.sort_by(|a, b| b.1.cmp(&a.1).then(b.0.cmp(&a.0)));
    for (_, _, ini) in found {
        let Ok(text) = std::fs::read_to_string(&ini) else { continue };
        let Some(raw) = text.lines().find_map(|l| {
            l.trim().strip_prefix("EAresStringSettingName::SavedCrosshairProfileData=").map(|v| v.trim().to_string())
        }) else {
            continue;
        };
        // a quoted JSON string whose content is the JSON: parse twice
        let inner: serde_json::Value = match serde_json::from_str::<String>(&raw) {
            Ok(s) => serde_json::from_str(&s).ok()?,
            Err(_) => serde_json::from_str(&raw).ok()?,
        };
        let cur = inner.get("currentProfile").and_then(|v| v.as_u64()).unwrap_or(0) as usize;
        if let Some(p) = inner.get("profiles").and_then(|v| v.as_array()).and_then(|a| a.get(cur)) {
            return Some(p.clone());
        }
    }
    None
}

/// Human-readable local date and time, with the UTC offset: "2026-11-25T12:04:53-03:00".
pub fn local_timestamp() -> String {
    Local::now().format("%Y-%m-%dT%H:%M:%S%:z").to_string()
}

/// Creates the directory for a new session with a timestamped name.
pub fn create_session_dir(base: &Path, game: &str) -> Result<PathBuf> {
    let stamp = Local::now().format("%Y-%m-%d_%H-%M-%S");
    let dir = base.join(format!("{game}_{stamp}"));
    std::fs::create_dir_all(&dir)
        .with_context(|| format!("creating {}", dir.display()))?;
    Ok(dir)
}

/// Lists sessions (subdirectories with manifest.json), most recent first.
pub fn list_sessions(base: &Path) -> Result<Vec<PathBuf>> {
    let mut out = Vec::new();
    if !base.exists() {
        return Ok(out);
    }
    for entry in std::fs::read_dir(base)? {
        let p = entry?.path();
        if p.is_dir() && p.join("manifest.json").exists() {
            out.push(p);
        }
    }
    out.sort();
    out.reverse();
    Ok(out)
}
