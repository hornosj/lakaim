//! aimscope — recorder and analyzer of aim mechanics (KovaaK's product, v1).

use anyhow::{bail, Context, Result};
use capture::recorder::{self, RecordParams};
use clap::{Parser, Subcommand};
use session::tools;
use std::path::PathBuf;
use std::time::Duration;

#[derive(Parser)]
#[command(name = "aimscope", version, about = "Analysis of aim mechanics/mouse control")]
struct Cli {
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(Subcommand)]
enum Cmd {
    /// Records a training session (Raw Input 1000Hz+ with QPC timestamps).
    Record {
        /// Base directory for sessions (default: %LOCALAPPDATA%\aimscope\sessions)
        #[arg(long)]
        out: Option<PathBuf>,
        /// Mouse DPI (needed to convert counts to degrees/cm)
        #[arg(long)]
        dpi: Option<f64>,
        /// In-game sensitivity
        #[arg(long)]
        sens: Option<f64>,
        /// Sens scale: valorant | cs | overwatch (default: valorant)
        #[arg(long, default_value = "valorant")]
        sens_scale: String,
        /// KovaaK's stats folder (default: autodetect Steam)
        #[arg(long)]
        kovaaks_stats: Option<PathBuf>,
        /// Stop automatically after N seconds (for tests; default: Ctrl+C)
        #[arg(long)]
        duration: Option<u64>,
        /// Free-form note about the session (e.g. "rested", "after coffee")
        #[arg(long)]
        notes: Option<String>,
        /// Capture the screen (DXGI) for reaction time — game in borderless!
        #[arg(long)]
        screen: bool,
    },
    /// Runs the analysis (Python sidecar) on a recorded session.
    Analyze {
        /// Session directory (or "latest" for the most recent one)
        session: String,
        /// Base directory for sessions (to resolve "latest")
        #[arg(long)]
        out: Option<PathBuf>,
        /// Path to python.exe (default: autodetect the sidecar venv)
        #[arg(long)]
        python: Option<PathBuf>,
        /// Open report.html in the browser when done
        #[arg(long)]
        open: bool,
    },
    /// Lists the recorded sessions.
    List {
        #[arg(long)]
        out: Option<PathBuf>,
    },
}

fn base_dir(out: Option<PathBuf>) -> PathBuf {
    out.unwrap_or_else(tools::default_base_dir)
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    match cli.cmd {
        Cmd::Record { out, dpi, sens, sens_scale, kovaaks_stats, duration, notes, screen } => {
            record(out, dpi, sens, sens_scale, kovaaks_stats, duration, notes, screen)
        }
        Cmd::Analyze { session, out, python, open } => analyze(session, out, python, open),
        Cmd::List { out } => list(out),
    }
}

fn record(
    out: Option<PathBuf>,
    dpi: Option<f64>,
    sens: Option<f64>,
    sens_scale: String,
    kovaaks_stats: Option<PathBuf>,
    duration: Option<u64>,
    notes: Option<String>,
    screen: bool,
) -> Result<()> {
    if dpi.is_none() {
        eprintln!("[warning] --dpi not given: metrics will be in counts, not degrees/cm.");
    }
    let params = RecordParams { dpi, sens, sens_scale, notes, screen, ..Default::default() };
    let rec = recorder::begin(&base_dir(out), &params)?;
    if let Some(w) = &rec.screen_warning {
        eprintln!("[warning] {w}");
    }
    println!("Recording to {}", rec.dir.display());

    match duration {
        Some(secs) => {
            println!("Stopping automatically in {secs}s...");
            std::thread::sleep(Duration::from_secs(secs));
        }
        None => {
            println!("Train in KovaaK's. Ctrl+C to stop and save.");
            let (tx, rx) = std::sync::mpsc::channel();
            ctrlc::set_handler(move || {
                let _ = tx.send(());
            })?;
            let _ = rx.recv();
            println!("\nStopping...");
        }
    }

    let dir = rec.dir.clone();
    let (stats, screen_stats, copied) = rec.finish(kovaaks_stats)?;

    println!(
        "Captured {} events in {:.1}s ({:.0} Hz average) | interval p50 {:.2}ms p99 {:.2}ms | largest gap {:.1}ms | {} clicks",
        stats.events, stats.duration_s, stats.mean_rate_hz,
        stats.p50_interval_ms, stats.p99_interval_ms, stats.max_gap_ms, stats.left_clicks
    );
    if let Some(ss) = screen_stats {
        println!(
            "Screen: {} frames in {:.1}s ({:.0} fps) @ {}x{}",
            ss.frames, ss.duration_s, ss.mean_fps, ss.width, ss.height
        );
    }
    if copied == 0 {
        println!("[warning] no new KovaaK's CSV found.");
    } else {
        println!("{copied} KovaaK's CSV(s) copied to the session.");
    }
    println!("Session saved: {}", dir.display());
    println!("Analyze with: aimscope analyze \"{}\"", dir.display());
    Ok(())
}

fn resolve_session(session: &str, out: Option<PathBuf>) -> Result<PathBuf> {
    if session == "latest" {
        let sessions = session::list_sessions(&base_dir(out))?;
        return sessions.into_iter().next().context("no session found");
    }
    let p = PathBuf::from(session);
    if !p.join("manifest.json").exists() {
        bail!("{} is not a valid session directory (no manifest.json)", p.display());
    }
    Ok(p)
}

fn analyze(session: String, out: Option<PathBuf>, python: Option<PathBuf>, open: bool) -> Result<()> {
    let dir = resolve_session(&session, out)?;
    let py = tools::find_python(python);
    println!("Analyzing {} (python: {})", dir.display(), py.display());
    tools::run_sidecar(&py, &dir, false)?;

    let report = dir.join("report.html");
    if open && report.exists() {
        tools::open_path(&report)?;
    }
    Ok(())
}

fn list(out: Option<PathBuf>) -> Result<()> {
    let base = base_dir(out);
    let sessions = session::list_sessions(&base)?;
    if sessions.is_empty() {
        println!("No sessions in {}", base.display());
        return Ok(());
    }
    for s in sessions {
        let analyzed = s.join("metrics.json").exists();
        let csvs = std::fs::read_dir(&s)?
            .filter_map(|e| e.ok())
            .filter(|e| e.path().extension().and_then(|x| x.to_str()) == Some("csv"))
            .count();
        println!(
            "{}  [{} CSV{}]{}",
            s.display(),
            csvs,
            if csvs == 1 { "" } else { "s" },
            if analyzed { "  (analyzed)" } else { "" }
        );
    }
    Ok(())
}
