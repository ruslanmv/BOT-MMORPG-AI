// SPDX-License-Identifier: GPL-3.0-or-later (part of a patched Veloren client, GPL-3.0; dev only, never shipped)
//! A control channel for our own copy of the Veloren client: our test program plays from the PICTURE with the same
//! controls a person has (W A S D, space, mouse), inside this window only. The PC's real mouse is never touched.
//!
//! On only when VELOREN_PILOT=<loopback ip:port>; any other address ends the program. JSON lines on stdin:
//!   {"w":true,"yaw":0.05,"pitch":0.0}   keys stay held until changed; yaw/pitch are one mouse move, in radians
//!   {"sub":[x,y,z]}                     where the teacher (the villagers' path finder) should head; for training only
//!   {"look":[x,y]}                      put the camera in this direction (start of a run)
//! stdout, one per picture: a JSON line ("bytes": size of the picture), then that many bytes of RGB, 160 x 90.
//!   {"go":[x,y,z]}                      ask our own server to put the character there, before a walk only
//!   {"safe":true}                       nothing can hurt the character for 15 minutes (walking lessons, own server)
//! Position and teacher are for training and scoring. The player that is tested gets the picture alone.
use crate::{key_state::KeyState, scene::Scene, window::Window};
use client::{Client, WorldExt};
use common::{
    comp::{self, InputKind},
    path::{Chaser, TraversalConfig},
    resources::Time,
    vol::ReadVol,
};
use serde::Deserialize;
use std::{
    io::{BufRead, Write},
    net::SocketAddr,
    sync::{
        Mutex, OnceLock,
        atomic::{AtomicU32, Ordering},
    },
};
use vek::*;

const EVERY: u64 = 3; // ten pictures a second, like the app's recorder

/// 30 game pictures a second; twice that while filming, so that a 30 fps video never shows one twice.
pub fn fps() -> u32 { if get().is_some_and(|p| p.show) { 60 } else { 30 } }

const SIZE: (u32, u32) = (160, 90);

// Explicit recording mode only. x varies fastest, then y, then z (up).
// A partial-height sprite is ambiguous for a voxel walker. Never call it air.
fn ground_sample(client: &Client, pos: Vec3<f32>) -> String {
    let terrain = client.state().terrain();
    let centre = pos.map(|v| v.floor() as i32);
    let mut sample = String::with_capacity(33 * 33 * 33);
    for z in -16..=16 {
        for y in -16..=16 {
            for x in -16..=16 {
                let p = centre + Vec3::new(x, y, z);
                sample.push(match terrain.get(p) {
                    Err(_) => '?',
                    Ok(b) if b.kind().is_liquid() => '~',
                    Ok(b) if b.kind().is_filled() => '#',
                    Ok(b) if b.is_solid() => '?',
                    Ok(_) => '.',
                });
            }
        }
    }
    sample
}

#[derive(Deserialize, Default)]
#[serde(default)]
struct Cmd {
    w: Option<bool>,
    a: Option<bool>,
    s: Option<bool>,
    d: Option<bool>,
    jump: Option<bool>,
    yaw: f32,
    pitch: f32,
    look: Option<[f32; 2]>,
    sub: Option<[f32; 3]>,
    go: Option<[f32; 3]>,
    safe: Option<bool>,
    respawn: Option<bool>,
    quit: Option<bool>,
}

#[derive(Default)]
struct State {
    keys: [bool; 5], // w a s d jump
    jumping: bool,
    turn: Vec2<f32>,
    look: Option<[f32; 2]>,
    sub: Option<Vec3<f32>>,
    go: Option<[f32; 3]>,
    safe: bool,
    respawn: bool,
    joined: bool,
    created: bool,
    chaser: Chaser,
    tick: u64,
}

pub struct Pilot {
    pub server: String,
    pub name: String,
    ground: bool,
    pub show: bool, // VELOREN_PILOT_SHOW: the window can be seen, for a video
    state: Mutex<State>,
}

static PILOT: OnceLock<Option<Pilot>> = OnceLock::new();
static WAITING: AtomicU32 = AtomicU32::new(0); // pictures on their way out

/// Counts one picture until it is written or dropped (the renderer may skip a frame and drop the request).
struct Token;
impl Token {
    fn new() -> Self {
        WAITING.fetch_add(1, Ordering::Relaxed);
        Token
    }
}
impl Drop for Token {
    fn drop(&mut self) { WAITING.fetch_sub(1, Ordering::Relaxed); }
}

pub fn get() -> Option<&'static Pilot> {
    PILOT
        .get_or_init(|| {
            let server = std::env::var("VELOREN_PILOT").ok()?;
            if !server.parse::<SocketAddr>().is_ok_and(|a| a.ip().is_loopback()) {
                eprintln!("pilot: only our own offline server (loopback) is allowed, not {server}");
                std::process::exit(2);
            }
            std::thread::spawn(read);
            Some(Pilot {
                server,
                name: std::env::var("VELOREN_PILOT_NAME").unwrap_or_else(|_| "pilot".into()),
                ground: std::env::var_os("VELOREN_PILOT_GROUND").is_some(),
                show: std::env::var_os("VELOREN_PILOT_SHOW").is_some(),
                state: Mutex::default(),
            })
        })
        .as_ref()
}

fn read() {
    for line in std::io::stdin().lock().lines().map_while(Result::ok) {
        let c: Cmd = match serde_json::from_str(&line) {
            Ok(c) => c,
            Err(e) => {
                eprintln!("pilot: bad command: {e}");
                continue;
            },
        };
        if c.quit == Some(true) {
            std::process::exit(0);
        }
        let Some(p) = get() else { return };
        let mut s = p.state.lock().unwrap();
        for (i, k) in [c.w, c.a, c.s, c.d, c.jump].into_iter().enumerate() {
            if let Some(v) = k {
                s.keys[i] = v;
            }
        }
        s.turn += Vec2::new(c.yaw, c.pitch);
        s.respawn |= c.respawn == Some(true);
        if c.look.is_some() {
            s.look = c.look;
        }
        s.safe |= c.safe == Some(true);
        if c.go.is_some() {
            s.go = c.go;
        }
        if let Some(t) = c.sub {
            s.sub = Some(Vec3::from(t));
            s.chaser = Chaser::default();
        }
    }
    std::process::exit(0); // the test program is gone
}

impl Pilot {
    /// Character screen: play the first character, or make one.
    pub fn join(&self, client: &mut Client) {
        let mut s = self.state.lock().unwrap();
        if s.joined || client.character_list().loading {
            return;
        }
        let first = client.character_list().characters.first().and_then(|c| c.character.id);
        if let Some(id) = first {
            s.joined = true;
            client.request_character(id, common::ViewDistances { terrain: 10, entity: 10 });
        } else if !s.created {
            s.created = true;
            client.create_character(
                self.name.clone(),
                Some("common.items.weapons.sword.starter".into()),
                None,
                comp::Body::Humanoid(comp::humanoid::Body::random()),
                false,
                None,
            );
        }
    }

    /// Once per game tick, before the client turns keys into movement.
    pub fn drive(&self, keys: &mut KeyState, scene: &mut Scene, client: &mut Client, window: &mut Window) {
        let mut guard = self.state.lock().unwrap();
        let s = &mut *guard;
        keys.up = s.keys[0];
        keys.left = s.keys[1];
        keys.down = s.keys[2];
        keys.right = s.keys[3];
        if s.keys[4] != s.jumping {
            s.jumping = s.keys[4];
            client.handle_input(InputKind::Jump, s.jumping, None, None);
        }
        if std::mem::take(&mut s.respawn) {
            client.respawn();
        }
        if std::mem::take(&mut s.safe) {
            let args = ["invulnerability", "1", "900"].map(String::from).to_vec();
            client.send_command("buff".into(), args);
        }
        if let Some(to) = s.go.take() {
            client.send_command("goto".into(), to.iter().map(|v| v.to_string()).collect());
        }
        let cam = scene.camera_mut();
        if let Some([x, y]) = s.look.take() {
            cam.set_orientation_instant(Vec3::new(x.atan2(y), if self.ground { 0.44 } else { 0.2 }, 0.0));
        }
        let turn = std::mem::take(&mut s.turn);
        if turn != Vec2::zero() {
            cam.rotate_by(Vec3::new(turn.x, turn.y, 0.0));
        }
        s.tick += 1;
        let Some(pos) = client.position() else { return };
        let teacher = teach(client, &mut s.chaser, s.sub);
        // never queue pictures: a slow reader gets fewer of them, not older ones
        if s.tick % (EVERY * (fps() / 30) as u64) != 0 || WAITING.load(Ordering::Relaxed) > 1 {
            return;
        }
        let fwd = cam.forward_xy();
        let pitch = cam.get_orientation().y;
        if self.ground {
            // Loaded voxels can precede their meshes by many seconds on software renderers.
            // Wait for all chunks intersecting the camera and six-metre probes.
            let grid = client.state().terrain();
            let cell = pos.map(|v| v.floor() as i32);
            for x in [-10, 0, 10] {
                for y in [-10, 0, 10] {
                    let key = grid.pos_key(cell + Vec3::new(x, y, 0));
                    if scene.terrain().get(key).is_none() {
                        if s.tick % 30 == 0 {
                            eprintln!("pilot: waiting for {key:?} near {cell:?}, {} chunks drawn", scene.terrain().chunk_count());
                        }
                        return;
                    }
                }
            }
        }
        let vel = client.current::<comp::Vel>().map_or(Vec3::zero(), |v| v.0);
        let size = if self.ground { (448, 256) } else { SIZE };
        let mut meta = serde_json::json!({
            "t": "frame", "tick": s.tick, "pos": [pos.x, pos.y, pos.z], "fwd": [fwd.x, fwd.y], "vel": [vel.x, vel.y, vel.z],
            "pitch": pitch, "dead": client.current::<comp::Health>().is_some_and(|h| h.is_dead),
            "teacher": teacher, "keys": s.keys, "bytes": size.0 * size.1 * 3,
        });
        if self.ground {
            meta["ground"] = serde_json::Value::String(ground_sample(client, pos));
        }
        let token = Token::new();
        window.renderer_mut().create_screenshot(move |img| {
            if let Ok(img) = img {
                let small = image::imageops::resize(&img, size.0, size.1, image::imageops::FilterType::Triangle);
                let mut o = std::io::stdout().lock();
                let _ = writeln!(o, "{meta}").and_then(|_| o.write_all(small.as_raw())).and_then(|_| o.flush());
            }
            drop(token);
        });
    }
}

/// The step the villagers' own path finder would take now (same as in questbot).
fn teach(client: &Client, chaser: &mut Chaser, sub: Option<Vec3<f32>>) -> Option<[f32; 4]> {
    let (pos, mut tgt) = (client.position()?, sub?);
    let terrain = client.state().terrain();
    let cell = tgt.map(|e| e.floor() as i32);
    let loaded = terrain.contains_key(terrain.pos_key(cell));
    if loaded {
        let solid = |z: i32| terrain.get(Vec3::new(cell.x, cell.y, z)).is_ok_and(|b| b.is_solid());
        if let Some(z) = (0..60)
            .flat_map(|d| [cell.z + d, cell.z - d])
            .find(|z| solid(z - 1) && !solid(*z) && !solid(z + 1))
        {
            tgt.z = z as f32;
        }
    }
    let vel = client.current::<comp::Vel>().map_or(Vec3::zero(), |v| v.0);
    let phys = client.current::<comp::PhysicsState>()?;
    let time = *client.state().ecs().read_resource::<Time>();
    chaser
        .chase(&*terrain, pos, vel, tgt, TraversalConfig {
            node_tolerance: 0.3 + vel.magnitude() * 0.05,
            slow_factor: 0.5,
            on_ground: phys.on_ground.is_some(),
            in_liquid: phys.in_liquid().is_some(),
            min_tgt_dist: 1.5,
            moving_body: client.current::<comp::Body>(),
            vectored_propulsion: false,
            is_target_loaded: loaded,
        }, &time)
        .map(|(b, sp, _stuck)| [b.x, b.y, b.z, sp])
}
