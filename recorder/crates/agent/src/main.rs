//! lakaim-recorder: the Lakaim recorder as a local service.
//!
//! The website (lakaim.fly.dev) talks to it at http://127.0.0.1:47800:
//!
//!   GET  /status                        recording? for how long? how many events?
//!   POST /record/start  {game, dpi, sens, sens_scale, enemy_color, fov_h, notes}
//!   POST /record/stop                   stops and returns the statistics
//!   GET  /sessions                      recordings, newest first
//!   GET  /sessions/<name>/<file>        one file of a recording (fixed allowlist)
//!
//! Only Lakaim origins are accepted (LAKAIM_ORIGINS adds more). An HTTPS
//! site calling 127.0.0.1 goes through Chrome's "private network" preflight:
//! we answer Access-Control-Allow-Private-Network: true.

use anyhow::{Context, Result};
use capture::recorder::{self, RecordParams, Recording};
use serde::Deserialize;
use serde_json::{json, Value};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::atomic::Ordering;
use std::time::Instant;
use tiny_http::{Header, Method, Request, Response, Server};

const ADDR: &str = "127.0.0.1:47800";
const MAX_BODY: usize = 16 * 1024;
const FILES: [&str; 6] = [
    "manifest.json",
    "mouse.parquet",
    "enemies.parquet",
    "screen.parquet",
    "screen_stats.json",
    "capture_stats.json",
];
const DEFAULT_ORIGINS: [&str; 5] = [
    "https://lakaim.fly.dev",
    "http://localhost:8000",
    "http://localhost:8001",
    "http://localhost:5173",
    "http://127.0.0.1:8000",
];

#[derive(Deserialize, Default)]
struct StartBody {
    game: Option<String>,
    dpi: Option<f64>,
    sens: Option<f64>,
    sens_scale: Option<String>,
    enemy_color: Option<String>,
    fov_h: Option<f64>,
    notes: Option<String>,
    /// save debug frames (what the detector saw) in the session's debug/ folder
    debug_frames: Option<bool>,
}

struct Live {
    rec: Recording,
    started: Instant,
    game: String,
    enemy_color: Option<String>,
}

fn base_dir() -> PathBuf {
    std::env::var_os("LAKAIM_SESSIONS")
        .map(PathBuf::from)
        .or_else(|| std::env::var_os("LOCALAPPDATA").map(|p| PathBuf::from(p).join("lakaim").join("sessions")))
        .unwrap_or_else(|| PathBuf::from("lakaim-sessions"))
}

fn origins() -> Vec<String> {
    let mut v: Vec<String> = DEFAULT_ORIGINS.iter().map(|s| s.to_string()).collect();
    if let Ok(extra) = std::env::var("LAKAIM_ORIGINS") {
        v.extend(extra.split(',').map(|s| s.trim().to_string()).filter(|s| !s.is_empty()));
    }
    v
}

fn header(name: &str, value: &str) -> Header {
    Header::from_bytes(name.as_bytes(), value.as_bytes()).expect("ASCII header")
}

/// The request's origin. None = no Origin header (curl, this PC itself): accepted.
/// Some(Err) = an origin that is not Lakaim's: refused.
fn origin_of(req: &Request, allowed: &[String]) -> Option<Result<String, String>> {
    let o = req.headers().iter().find(|h| h.field.equiv("Origin"))?.value.as_str().to_string();
    Some(if allowed.iter().any(|a| a == &o) { Ok(o) } else { Err(o) })
}

fn cors(mut r: Response<std::io::Cursor<Vec<u8>>>, origin: &Option<String>) -> Response<std::io::Cursor<Vec<u8>>> {
    if let Some(o) = origin {
        r.add_header(header("Access-Control-Allow-Origin", o));
        r.add_header(header("Vary", "Origin"));
    }
    r
}

fn json_resp(status: u16, v: &Value, origin: &Option<String>) -> Response<std::io::Cursor<Vec<u8>>> {
    let r = Response::from_data(serde_json::to_vec(v).unwrap())
        .with_status_code(status)
        .with_header(header("Content-Type", "application/json"));
    cors(r, origin)
}

fn safe_session(base: &Path, name: &str) -> Option<PathBuf> {
    // only the name of a session folder: letters, digits, _ and -
    if name.is_empty() || !name.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-') {
        return None;
    }
    let p = base.join(name);
    p.join("manifest.json").exists().then_some(p)
}

fn list_sessions(base: &Path) -> Result<Value> {
    let mut out = Vec::new();
    for dir in session::list_sessions(base)? {
        let name = dir.file_name().and_then(|n| n.to_str()).unwrap_or_default().to_string();
        let manifest = session::Manifest::load(&dir).ok();
        let files: Vec<Value> = FILES
            .iter()
            .filter_map(|f| std::fs::metadata(dir.join(f)).ok().map(|m| json!({"name": f, "bytes": m.len()})))
            .collect();
        out.push(json!({
            "name": name,
            "game": manifest.as_ref().map(|m| m.game.clone()),
            "created_unix_ns": manifest.as_ref().map(|m| m.unix_ns_at_start),
            "enemy_color": manifest.as_ref().and_then(|m| m.enemy_color.clone()),
            "files": files,
        }));
    }
    Ok(json!(out))
}

fn start(body: StartBody, base: &Path) -> Result<Live> {
    let game = body.game.unwrap_or_else(|| "valorant".into());
    let enemies = match body.enemy_color.as_deref() {
        None | Some("") if game == "valorant" => Some(vision::EnemyColor::Red),
        None | Some("") | Some("none") => None,
        Some(c) => Some(vision::EnemyColor::parse(c).with_context(|| format!("unknown color: {c}"))?),
    };
    let params = RecordParams {
        dpi: body.dpi,
        sens: body.sens,
        sens_scale: body.sens_scale.unwrap_or_else(|| "valorant".into()),
        notes: body.notes,
        screen: true,
        game: game.clone(),
        enemies,
        fov_h: body.fov_h.or(if game == "valorant" { Some(103.0) } else { None }),
        game_window_mode: if game == "valorant" { session::valorant_window_mode().map(|(m, _)| m) } else { None },
        debug_frames: body.debug_frames.unwrap_or(false),
    };
    let enemy_color = enemies.map(|c| format!("{c:?}").to_lowercase());
    let rec = recorder::begin(base, &params)?;
    Ok(Live { rec, started: Instant::now(), game, enemy_color })
}

fn main() -> Result<()> {
    let base = base_dir();
    std::fs::create_dir_all(&base)?;
    let allowed = origins();
    let server = Server::http(ADDR).map_err(|e| anyhow::anyhow!("could not open {ADDR}: {e}"))?;
    println!("lakaim-recorder {} listening on http://{ADDR}", env!("CARGO_PKG_VERSION"));
    println!("recordings in {}", base.display());
    println!("allowed origins: {}", allowed.join(", "));

    let mut live: Option<Live> = None;
    for mut req in server.incoming_requests() {
        let origin = match origin_of(&req, &allowed) {
            Some(Err(o)) => {
                eprintln!("[refused] origin {o}");
                let _ = req.respond(Response::from_string("origin not allowed").with_status_code(403));
                continue;
            }
            Some(Ok(o)) => Some(o),
            None => None,
        };
        let method = req.method().clone();
        let url = req.url().to_string();
        let path = url.split('?').next().unwrap_or("").trim_end_matches('/').to_string();

        if method == Method::Options {
            // CORS and "private network" preflight (HTTPS site -> 127.0.0.1)
            let mut r = cors(Response::from_data(Vec::new()).with_status_code(204), &origin);
            r.add_header(header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS"));
            r.add_header(header("Access-Control-Allow-Headers", "content-type"));
            r.add_header(header("Access-Control-Allow-Private-Network", "true"));
            r.add_header(header("Access-Control-Max-Age", "600"));
            let _ = req.respond(r);
            continue;
        }

        let resp = match (method, path.as_str()) {
            (Method::Get, "/status") => {
                let v = match &live {
                    Some(l) => {
                        let counters = l.rec.live();
                        let screen = l.rec.live_screen().map(|s| {
                            let last = s.last_frame_qpc.load(Ordering::Relaxed);
                            let since = (last > 0)
                                .then(|| (capture::qpc_now() - last) as f64 / capture::qpc_frequency() as f64);
                            json!({
                                "capturing": s.capturing.load(Ordering::Relaxed),
                                "frames": s.frames.load(Ordering::Relaxed),
                                "enemy_frames": s.enemy_frames.load(Ordering::Relaxed),
                                "enemy_boxes": s.enemy_boxes.load(Ordering::Relaxed),
                                "reopens": s.reopens.load(Ordering::Relaxed),
                                "since_last_frame_s": since,
                                "last_error": s.last_error.lock().unwrap().clone(),
                            })
                        });
                        json!({
                            "version": env!("CARGO_PKG_VERSION"),
                            "recording": true,
                            "game": l.game,
                            "session": l.rec.dir.file_name().and_then(|n| n.to_str()),
                            "elapsed_s": l.started.elapsed().as_secs_f64(),
                            "mouse_events": counters.events.load(Ordering::Relaxed),
                            "screen_frames": l.rec.live_screen_frames(),
                            "screen_warning": l.rec.screen_warning,
                            "screen": screen,
                            "enemy_color": l.enemy_color,
                            "valorant_window_mode": session::valorant_window_mode().map(|(m, _)| m),
                        })
                    }
                    None => json!({
                        "version": env!("CARGO_PKG_VERSION"),
                        "recording": false,
                        // the website warns BEFORE recording if Valorant is in exclusive fullscreen
                        "valorant_window_mode": session::valorant_window_mode().map(|(m, _)| m),
                    }),
                };
                json_resp(200, &v, &origin)
            }
            // 0.3.5: the player's Valorant crosshair, so the trainer draws the same one
            (Method::Get, "/crosshair") => json_resp(200, &json!({"profile": session::valorant_crosshair_profile()}), &origin),
            (Method::Post, "/record/start") => {
                if live.is_some() {
                    json_resp(409, &json!({"error": "already recording"}), &origin)
                } else {
                    let mut raw = String::new();
                    let _ = req.as_reader().take(MAX_BODY as u64).read_to_string(&mut raw);
                    let body: StartBody = if raw.trim().is_empty() {
                        StartBody::default()
                    } else {
                        match serde_json::from_str(&raw) {
                            Ok(b) => b,
                            Err(e) => {
                                let _ = req.respond(json_resp(400, &json!({"error": format!("invalid JSON: {e}")}), &origin));
                                continue;
                            }
                        }
                    };
                    match start(body, &base) {
                        Ok(l) => {
                            let v = json!({
                                "recording": true,
                                "session": l.rec.dir.file_name().and_then(|n| n.to_str()),
                                "screen_warning": l.rec.screen_warning,
                            });
                            println!("[recording] {}", l.rec.dir.display());
                            live = Some(l);
                            json_resp(200, &v, &origin)
                        }
                        Err(e) => json_resp(500, &json!({"error": format!("{e:#}")}), &origin),
                    }
                }
            }
            (Method::Post, "/record/stop") => match live.take() {
                None => json_resp(409, &json!({"error": "not recording"}), &origin),
                Some(l) => {
                    let name = l.rec.dir.file_name().and_then(|n| n.to_str()).unwrap_or_default().to_string();
                    match l.rec.finish(None) {
                        Ok((stats, screen, _)) => {
                            println!("[saved] {name}");
                            json_resp(200, &json!({"session": name, "mouse": stats, "screen": screen}), &origin)
                        }
                        Err(e) => json_resp(500, &json!({"error": format!("{e:#}")}), &origin),
                    }
                }
            },
            (Method::Get, "/sessions") => match list_sessions(&base) {
                Ok(v) => json_resp(200, &v, &origin),
                Err(e) => json_resp(500, &json!({"error": format!("{e:#}")}), &origin),
            },
            // the player deletes a recording from the site (0.3.4): only a recording folder
            // (safe_session: a plain name with a manifest), never the one being recorded
            (Method::Delete, p) if p.starts_with("/sessions/") && !p["/sessions/".len()..].contains('/') => {
                let name = &p["/sessions/".len()..];
                let recording_now = live
                    .as_ref()
                    .and_then(|l| l.rec.dir.file_name().and_then(|n| n.to_str()).map(|n| n == name))
                    .unwrap_or(false);
                if recording_now {
                    json_resp(409, &json!({"error": "this recording is in progress: stop it first"}), &origin)
                } else {
                    match safe_session(&base, name) {
                        Some(dir) => match std::fs::remove_dir_all(&dir) {
                            Ok(()) => {
                                println!("[deleted] {name}");
                                json_resp(200, &json!({"deleted": name}), &origin)
                            }
                            Err(e) => json_resp(500, &json!({"error": format!("could not delete: {e}")}), &origin),
                        },
                        None => json_resp(404, &json!({"error": "recording does not exist"}), &origin),
                    }
                }
            }
            (Method::Get, p) if p.starts_with("/sessions/") => {
                let parts: Vec<&str> = p["/sessions/".len()..].split('/').collect();
                match parts.as_slice() {
                    [name, file] if FILES.contains(file) => match safe_session(&base, name) {
                        Some(dir) => match std::fs::read(dir.join(file)) {
                            Ok(bytes) => cors(
                                Response::from_data(bytes).with_header(header("Content-Type", "application/octet-stream")),
                                &origin,
                            ),
                            Err(_) => json_resp(404, &json!({"error": "file does not exist in this recording"}), &origin),
                        },
                        None => json_resp(404, &json!({"error": "recording does not exist"}), &origin),
                    },
                    _ => json_resp(404, &json!({"error": "unknown path"}), &origin),
                }
            }
            _ => json_resp(404, &json!({"error": "unknown path"}), &origin),
        };
        let _ = req.respond(resp);
    }
    Ok(())
}
