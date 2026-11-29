//! Runtime utilities shared between the CLI and the UI:
//! locate the sidecar's Python, run the analysis, find/copy KovaaK's CSVs.

use anyhow::{bail, Context, Result};
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

pub fn default_base_dir() -> PathBuf {
    dirs::data_local_dir()
        .unwrap_or_else(|| PathBuf::from("."))
        .join("aimscope")
        .join("sessions")
}

pub fn kovaaks_stats_dir(explicit: Option<PathBuf>) -> Option<PathBuf> {
    if let Some(p) = explicit {
        return p.exists().then_some(p);
    }
    [
        r"C:\Program Files (x86)\Steam\steamapps\common\FPSAimTrainer\FPSAimTrainer\stats",
        r"C:\Program Files\Steam\steamapps\common\FPSAimTrainer\FPSAimTrainer\stats",
    ]
    .iter()
    .map(PathBuf::from)
    .find(|p| p.exists())
}

/// Copies CSVs modified since `since` (with a 5s margin) into the session.
pub fn copy_new_csvs(stats_dir: &Path, session_dir: &Path, since: SystemTime) -> Result<usize> {
    let cutoff = since.checked_sub(Duration::from_secs(5)).unwrap_or(since);
    let mut n = 0;
    for entry in std::fs::read_dir(stats_dir)? {
        let p = entry?.path();
        if p.extension().and_then(|e| e.to_str()).is_some_and(|e| e.eq_ignore_ascii_case("csv"))
            && p.metadata()?.modified()? >= cutoff
        {
            let dest = session_dir.join(p.file_name().unwrap());
            std::fs::copy(&p, &dest).with_context(|| format!("copying {}", p.display()))?;
            n += 1;
        }
    }
    Ok(n)
}

/// Locates the sidecar's python: explicit > AIMSCOPE_PYTHON > repo venv > "python".
pub fn find_python(explicit: Option<PathBuf>) -> PathBuf {
    if let Some(p) = explicit {
        return p;
    }
    if let Ok(p) = std::env::var("AIMSCOPE_PYTHON") {
        return PathBuf::from(p);
    }
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        let mut d = exe.parent().map(|p| p.to_path_buf());
        while let Some(dir) = d {
            candidates.push(dir.join("sidecar").join(".venv").join("Scripts").join("python.exe"));
            d = dir.parent().map(|p| p.to_path_buf());
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        candidates.push(cwd.join("sidecar").join(".venv").join("Scripts").join("python.exe"));
    }
    candidates
        .into_iter()
        .find(|p| p.exists())
        .unwrap_or_else(|| PathBuf::from("python"))
}

/// Runs the sidecar. `quiet`: captures the output (for the UI, no console window);
/// otherwise inherits stdio (CLI).
pub fn run_sidecar(python: &Path, session_dir: &Path, quiet: bool) -> Result<String> {
    let mut cmd = std::process::Command::new(python);
    cmd.arg("-m").arg("aimscope_sidecar").arg(session_dir);
    if quiet {
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
        }
        let out = cmd.output().with_context(|| format!("running {}", python.display()))?;
        let text = format!(
            "{}{}",
            String::from_utf8_lossy(&out.stdout),
            String::from_utf8_lossy(&out.stderr)
        );
        if !out.status.success() {
            bail!("sidecar failed:\n{text}");
        }
        Ok(text)
    } else {
        let status = cmd.status().with_context(|| format!("running {}", python.display()))?;
        if !status.success() {
            bail!("Python sidecar exited with an error ({status})");
        }
        Ok(String::new())
    }
}

/// Runs the Embabel narrative agent (the coach's Maven fat-jar). Requires the
/// built jar (`mvn package` in coach/) and Java 21; LLM via NVIDIA_APIKEY (NVIDIA
/// build) — without a key the agent degrades to the deterministic fallback and
/// still delivers.
pub fn run_narrate() -> Result<String> {
    run_agent_jar(&[])
}

/// Interprets the natural-language goal (the fat-jar's "objective" agent).
/// The UI writes the text to profile.json first; the agent writes objective.json
/// and updates profile.json itself (mode/focus/game).
pub fn run_objective() -> Result<String> {
    run_agent_jar(&["objective"])
}

fn run_agent_jar(args: &[&str]) -> Result<String> {
    let coach = find_coach_dir().context("coach/ not found")?;
    let jar = coach.join("target").join("aimscope-coach.jar");
    if !jar.exists() {
        bail!(
            "aimscope-coach.jar not found — run `mvn -q -DskipTests package` in {}",
            coach.display()
        );
    }
    let mut cmd = std::process::Command::new("java");
    cmd.arg("-jar").arg(&jar).args(args).current_dir(&coach);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let out = cmd.output().context("running java (is JDK 21 installed?)")?;
    let text = format!(
        "{}{}",
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    );
    if !out.status.success() {
        bail!("narrative agent failed:\n{text}");
    }
    Ok(text)
}

/// Coach reset: deletes the recorded sessions, user.db and the coach's outputs.
/// Clears the LEARNED state, not the preferences: config.json, profile/goal
/// and the KovaaK's API cache stay intact.
pub fn reset_coach_data() -> Result<()> {
    let base = dirs::data_local_dir()
        .unwrap_or_else(|| PathBuf::from("."))
        .join("aimscope");
    let sessions = default_base_dir();
    if sessions.exists() {
        std::fs::remove_dir_all(&sessions)
            .with_context(|| format!("deleting {}", sessions.display()))?;
    }
    std::fs::create_dir_all(&sessions)?;
    let db = base.join("user.db");
    if db.exists() {
        std::fs::remove_file(&db).with_context(|| format!("deleting {}", db.display()))?;
    }
    let out = coach_out_dir();
    if out.exists() {
        std::fs::remove_dir_all(&out).with_context(|| format!("deleting {}", out.display()))?;
    }
    Ok(())
}

/// Opens a file with the default Windows app (e.g. report.html in the browser).
pub fn open_path(path: &Path) -> Result<()> {
    std::process::Command::new("cmd")
        .args(["/C", "start", ""])
        .arg(path)
        .spawn()?;
    Ok(())
}

/// Locates the coach/ directory (deps.edn) walking up from the exe and the cwd.
pub fn find_coach_dir() -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        let mut d = exe.parent().map(|p| p.to_path_buf());
        while let Some(dir) = d {
            candidates.push(dir.join("coach"));
            d = dir.parent().map(|p| p.to_path_buf());
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        candidates.push(cwd.join("coach"));
    }
    candidates.into_iter().find(|p| p.join("deps.edn").exists())
}

/// The coach's output (diagnosis.json / plan.json / outcome.json).
pub fn coach_out_dir() -> PathBuf {
    dirs::data_local_dir()
        .unwrap_or_else(|| PathBuf::from("."))
        .join("aimscope")
        .join("coach")
}

/// Runs the Clojure coach (`clojure -M:run <cmd> --sessions <dir>`), silently.
/// Best-effort by design: without Clojure installed, the base product keeps working
/// (ADR 0002: the coach is optional at runtime).
pub fn run_coach(command: &str, sessions: &Path) -> Result<String> {
    let coach = find_coach_dir()
        .context("coach/ directory not found (run the UI from the repo)")?;
    // via cmd: scoop's `clojure` is a shim; cmd resolves PATH normally
    let mut cmd = std::process::Command::new("cmd");
    cmd.args(["/C", "clojure", "-M:run", command, "--sessions"])
        .arg(sessions)
        .current_dir(&coach);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let out = cmd.output().context("running clojure (is it installed?)")?;
    let text = format!(
        "{}{}",
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    );
    if !out.status.success() {
        bail!("coach failed:\n{text}");
    }
    Ok(text)
}
