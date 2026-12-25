// SPDX-License-Identifier: GPL-3.0-or-later (links Veloren's crates, GPL-3.0)
//! A headless Veloren player for our own offline server: JSON lines on stdin/stdout, no graphics.
//!
//! It is an ordinary client of the official protocol: it knows what the server sends to any player (terrain near it,
//! creatures in view, the world map, dialogue) and can do what a player can do (move, jump, talk, fight). It connects to
//! the address given on the command line, which must be loopback: this program refuses every other server.
//!
//!   questbot 127.0.0.1:14004 <name> [ticks per observation] [starting town 0-4]
use client::{addr::ConnectionArgs, Client, ClientType, EcsEntity, Event, Join, LendJoin, WorldExt};
use common::{
    ViewDistances,
    clock::Clock,
    comp::{self, ControllerInputs, InputKind},
    path::{Chaser, TraversalConfig},
    resources::Time,
    rtsim::{Dialogue, DialogueKind, Response},
    terrain::{Block, TerrainChunkSize},
    uid::Uid,
    vol::{ReadVol, RectVolSize},
};
use hashbrown::HashMap;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    io::{BufRead, Write},
    sync::{Arc, mpsc},
    time::Duration,
};
use vek::*;

const TPS: f64 = 30.0;
const R: i32 = 12; // the ground patch is (2R+1) x (2R+1) columns, 1 block apart
const UP: i32 = 6;
const DOWN: i32 = 12;

#[derive(Deserialize, Default, Debug)]
#[serde(default)]
struct Cmd {
    mv: Option<[f32; 2]>,
    jump: Option<bool>,
    glide: Option<bool>,
    letgo: Option<bool>, // let go of a wall (Veloren characters grab walls by themselves)
    primary: Option<bool>,
    roll: Option<bool>,
    look: Option<[f32; 3]>,
    mvz: Option<f32>,
    interact: Option<u64>,
    respond: Option<(u64, u16)>, // sender uid, response id
    ack: Option<u64>,
    end: Option<u64>,
    chat: Option<String>,
    respawn: Option<bool>,
    sub: Option<[f32; 3]>, // where the teacher (the villagers' own path finder) should head
    alt: Option<Vec<[i32; 2]>>,
    quit: Option<bool>,
}

fn out(v: Value) {
    let mut o = std::io::stdout().lock();
    let _ = writeln!(o, "{v}");
    let _ = o.flush();
}

/// Height (relative to the feet) of the walkable level nearest to the feet in one column, and whether it is water.
/// None: a wall as far as we look; the caller writes UP+1. A drop deeper than DOWN is -(DOWN+1).
fn column(get: &dyn Fn(Vec3<i32>) -> Option<Block>, x: i32, y: i32, feet: i32) -> (i32, u8) {
    let solid = |z: i32| get(Vec3::new(x, y, z)).is_some_and(|b| b.is_solid());
    let liquid = |z: i32| get(Vec3::new(x, y, z)).is_some_and(|b| b.is_liquid());
    let mut best: Option<i32> = None;
    for dz in -DOWN..=UP {
        let z = feet + dz;
        if solid(z - 1) && !solid(z) && !solid(z + 1) && best.is_none_or(|b: i32| dz.abs() < b.abs()) {
            best = Some(dz);
        }
    }
    let wet = (-2..=1).any(|d| liquid(feet + best.unwrap_or(0).max(-3) + d));
    match best {
        Some(dz) => (dz, wet as u8),
        None if solid(feet) || solid(feet + 1) => (UP + 1, wet as u8),
        None => (-(DOWN + 1), wet as u8),
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let addr = args.get(1).cloned().unwrap_or_else(|| "127.0.0.1:14004".into());
    let name = args.get(2).cloned().unwrap_or_else(|| "questbot".into());
    // which of the starting towns the game offers (a player picks one on the character screen); none = the game's choice
    let town: Option<usize> = args.get(4).and_then(|s| s.parse().ok());
    let every: u64 = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(6);
    if !(addr.starts_with("127.0.0.1:") || addr.starts_with("localhost:")) {
        out(json!({"t": "fatal", "why": "only our own server on this machine (loopback) is allowed"}));
        std::process::exit(2);
    }
    let runtime = Arc::new(tokio::runtime::Builder::new_multi_thread().worker_threads(2).enable_all().build().unwrap());
    let creds = client::StaticCredentialProvider {
        credentials_by_auth: [(None, client::Credentials::Username(name.clone()))].into(),
    };
    let mut client = match runtime.block_on(Client::new(
        ConnectionArgs::Tcp { hostname: addr, prefer_ipv6: false },
        Arc::clone(&runtime),
        None,
        &creds,
        &|_| {},
        |_| {},
        Default::default(),
        ClientType::Game,
    )) {
        Ok(c) => c,
        Err(e) => {
            out(json!({"t": "fatal", "why": format!("{e:?}")}));
            std::process::exit(3);
        },
    };
    let vd = ViewDistances { terrain: 8, entity: 8 };
    let (tx, rx) = mpsc::channel::<String>();
    std::thread::spawn(move || {
        for line in std::io::stdin().lock().lines() {
            match line {
                Ok(l) => {
                    if tx.send(l).is_err() {
                        break;
                    }
                },
                Err(_) => break,
            }
        }
        let _ = tx.send("{\"quit\":true}".into());
    });

    let mut clock = Clock::new(Duration::from_secs_f64(1.0 / TPS));
    client.load_character_list();
    let (mut asked_create, mut in_game, mut tick) = (false, false, 0u64);
    let mut inputs = ControllerInputs::default();
    let mut chaser = Chaser::default();
    let mut sub: Option<Vec3<f32>> = None;
    // the open dialogue per villager: id, tag, options
    let mut talks: HashMap<u64, (Dialogue<true>, HashMap<u16, Response>)> = HashMap::new();
    let mut jump_held = false;
    let mut falling = 0u8;
    let mut taught: Option<(Value, u64)> = None;

    loop {
        while let Ok(line) = rx.try_recv() {
            let c: Cmd = match serde_json::from_str(&line) {
                Ok(c) => c,
                Err(e) => {
                    out(json!({"t": "bad_cmd", "why": e.to_string()}));
                    continue;
                },
            };
            if c.quit == Some(true) {
                client.logout();
                let _ = client.tick(ControllerInputs::default(), Duration::from_millis(33));
                std::process::exit(0);
            }
            if let Some([x, y]) = c.mv {
                inputs.move_dir = Vec2::new(x, y);
                if let Some(d) = Vec2::new(x, y).try_normalized() {
                    inputs.look_dir = common::util::Dir::from_unnormalized(Vec3::new(d.x, d.y, 0.0)).unwrap_or_default();
                }
            }
            if let Some(z) = c.mvz {
                inputs.move_z = z;
            }
            if let Some(l) = c.look {
                if let Some(d) = common::util::Dir::from_unnormalized(Vec3::from(l)) {
                    inputs.look_dir = d;
                }
            }
            if let Some(j) = c.jump {
                if j != jump_held {
                    client.handle_input(InputKind::Jump, j, None, None);
                    jump_held = j;
                }
            }
            if c.letgo == Some(true) {
                client.cancel_climb();
                falling = 6;
            }
            if let Some(p) = c.primary {
                client.handle_input(InputKind::Primary, p, None, None);
            }
            if c.roll == Some(true) {
                client.handle_input(InputKind::Roll, true, None, None);
                client.handle_input(InputKind::Roll, false, None, None);
            }
            if let Some(g) = c.glide {
                if g != client.is_gliding() {
                    client.toggle_glide();
                }
            }
            let by_uid = |client: &Client, u: u64| -> Option<EcsEntity> {
                client.state().ecs().read_resource::<common::uid::IdMaps>().uid_entity(Uid(std::num::NonZeroU64::new(u)?))
            };
            if let Some(u) = c.interact {
                if let Some(e) = by_uid(&client, u) {
                    client.npc_interact(e);
                }
            }
            if let Some(u) = c.ack {
                if let (Some(e), Some((d, _))) = (by_uid(&client, u), talks.get(&u)) {
                    if let DialogueKind::Statement { tag, .. } = d.kind {
                        client.perform_dialogue(e, Dialogue { id: d.id, kind: DialogueKind::Ack { tag } });
                    }
                }
            }
            if let Some((u, rid)) = c.respond {
                if let (Some(e), Some((d, opts))) = (by_uid(&client, u), talks.get(&u)) {
                    if let (DialogueKind::Question { tag, .. }, Some(r)) = (&d.kind, opts.get(&rid)) {
                        client.perform_dialogue(e, Dialogue {
                            id: d.id,
                            kind: DialogueKind::Response { tag: *tag, response: r.clone(), response_id: rid },
                        });
                    }
                }
            }
            if let Some(u) = c.end {
                if let (Some(e), Some((d, _))) = (by_uid(&client, u), talks.remove(&u)) {
                    client.perform_dialogue(e, Dialogue { id: d.id, kind: DialogueKind::End });
                }
            }
            if let Some(m) = c.chat {
                client.send_chat(m);
            }
            if c.respawn == Some(true) {
                client.respawn();
            }
            if let Some(s) = c.sub {
                sub = Some(Vec3::from(s));
            }
            if let Some(cells) = c.alt {
                // the player's world map: land height per 32x32 m chunk
                let v: Vec<f32> =
                    cells.iter().map(|c| client.world_data().alt_at(Vec2::from(*c)).unwrap_or(-1.0)).collect();
                out(json!({"t": "alt", "v": v, "size": client.world_data().chunk_size().into_array(),
                           "sea": client.world_data().min_chunk_alt()}));
            }
        }

        let mut now = inputs.clone();
        if falling > 0 {
            falling -= 1;
            now.move_dir = Vec2::zero(); // pressing towards the wall would grab it again
        }
        let events = match client.tick(now, clock.game_dt()) {
            Ok(e) => e,
            Err(e) => {
                out(json!({"t": "fatal", "why": format!("{e:?}")}));
                std::process::exit(4);
            },
        };
        for ev in events {
            match ev {
                Event::Dialogue(uid, d) => {
                    let u = uid.0.get();
                    match &d.kind {
                        DialogueKind::Statement { msg, given_item, tag } => {
                            let gift = given_item.as_ref().map(|(i, n)| (format!("{:?}", i.id()), *n));
                            out(json!({"t": "say", "from": u, "msg": format!("{msg:?}"), "gift": gift, "tag": tag}));
                            talks.insert(u, (d, HashMap::new()));
                        },
                        DialogueKind::Question { msg, responses, tag } => {
                            let o: Vec<Value> =
                                responses.iter().map(|(i, r)| json!([i, format!("{:?}", r.msg)])).collect();
                            out(json!({"t": "ask", "from": u, "msg": format!("{msg:?}"), "options": o, "tag": tag}));
                            let opts = responses.iter().cloned().collect();
                            talks.insert(u, (d, opts));
                        },
                        DialogueKind::Marker(m) => out(json!({"t": "marker", "from": u, "pos": m.wpos.into_array(),
                            "kind": format!("{:?}", m.kind), "label": format!("{:?}", m.label)})),
                        DialogueKind::End => {
                            talks.remove(&u);
                            out(json!({"t": "end", "from": u}));
                        },
                        _ => {},
                    }
                },
                Event::CharacterCreated(id) => {
                    client.request_character(id, vd);
                    in_game = true;
                },
                Event::CharacterError(e) => out(json!({"t": "character_error", "why": e})),
                Event::Disconnect => {
                    out(json!({"t": "fatal", "why": "disconnected"}));
                    std::process::exit(5);
                },
                _ => {},
            }
        }
        client.cleanup();
        if !in_game && !client.character_list().loading {
            let first = client.character_list().characters.first().and_then(|c| c.character.id);
            if let Some(id) = first {
                client.request_character(id, vd);
                in_game = true;
            } else if !asked_create {
                asked_create = true;
                client.create_character(
                    name.clone(),
                    Some("common.items.weapons.sword.starter".into()),
                    None,
                    comp::Body::Humanoid(comp::humanoid::Body::random()),
                    false,
                    town.and_then(|i| {
                        let sites = client.possible_starting_sites();
                        (!sites.is_empty()).then(|| sites[i % sites.len()])
                    }),
                );
            }
        }
        tick += 1;
        if in_game {
            // the path finder searches a little on every call, so it is asked on every tick, not once per observation
            if let Some(t) = teach(&client, &mut chaser, sub) {
                taught = Some((t, tick));
            } else if taught.as_ref().is_some_and(|(_, at)| tick - at > 8) {
                taught = None;
            }
            if tick % every == 0 {
                // the teacher's planned route, a lesson for the learner: up to 24 blocks ahead
                let route: Vec<[i32; 3]> = if taught.is_some() {
                    chaser.get_route().map_or(Vec::new(), |r| {
                        r.get_path().iter().skip(r.next_idx()).take(24).map(|p| p.into_array()).collect()
                    })
                } else {
                    Vec::new()
                };
                observe(&client, tick, taught.as_ref().map(|t| &t.0), &route);
            }
        }
        clock.tick();
    }
}

/// The step the villagers' own path finder would take now towards `sub` (whose height is only roughly known).
fn teach(client: &Client, chaser: &mut Chaser, sub: Option<Vec3<f32>>) -> Option<Value> {
    let (pos, mut tgt) = (client.position()?, sub?);
    let terrain = client.state().terrain();
    let cell = tgt.map(|e| e.floor() as i32);
    let loaded = terrain.contains_key(terrain.pos_key(cell));
    if loaded {
        // stand the target on the walkable level nearest to the rough height
        let solid = |z: i32| terrain.get(Vec3::new(cell.x, cell.y, z)).is_ok_and(|b| b.is_solid());
        let found = (0..60)
            .flat_map(|d| [cell.z + d, cell.z - d])
            .find(|z| solid(z - 1) && !solid(*z) && !solid(z + 1));
        if let Some(z) = found {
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
        .map(|(b, sp, stuck)| json!([b.x, b.y, b.z, sp, stuck]))
}

fn observe(client: &Client, tick: u64, teacher: Option<&Value>, route: &[[i32; 3]]) {
    let Some(pos) = client.position() else { return };
    let ecs = client.state().ecs();
    let me = client.entity();
    let terrain = client.state().terrain();
    let feet = pos.z.round() as i32;
    let base = pos.xy().map(|e| e.floor() as i32);
    let get = |p: Vec3<i32>| terrain.get(p).ok().copied();
    let (mut h, mut w) = (Vec::with_capacity(625), Vec::with_capacity(625));
    for dy in -R..=R {
        for dx in -R..=R {
            let (a, b) = column(&get, base.x + dx, base.y + dy, feet);
            h.push(a);
            w.push(b);
        }
    }
    let vel = client.current::<comp::Vel>().map_or(Vec3::zero(), |v| v.0);
    let phys = client.current::<comp::PhysicsState>();
    let on_ground = phys.as_ref().is_some_and(|p| p.on_ground.is_some());
    let on_wall = phys.as_ref().is_some_and(|p| p.on_wall.is_some());
    let in_liquid = phys.as_ref().is_some_and(|p| p.in_liquid().is_some());
    let time = *ecs.read_resource::<Time>();
    let (positions, uids, bodies, stats, aligns, healths) = (
        ecs.read_storage::<comp::Pos>(),
        ecs.read_storage::<Uid>(),
        ecs.read_storage::<comp::Body>(),
        ecs.read_storage::<comp::Stats>(),
        ecs.read_storage::<comp::Alignment>(),
        ecs.read_storage::<comp::Health>(),
    );
    let ents = ecs.entities();
    let mut seen: Vec<Value> = Vec::new();
    for (e, p, u, b, s, al, hp) in
        (&ents, &positions, &uids, &bodies, &stats, (&aligns).maybe(), (&healths).maybe()).join()
    {
        if e == me || p.0.distance_squared(pos) > 120.0f32.powi(2) {
            continue;
        }
        let d = p.0 - pos;
        seen.push(json!({"u": u.0.get(), "d": [d.x, d.y, d.z], "human": matches!(b, comp::Body::Humanoid(_)),
            "name": format!("{:?}", s.name), "al": al.map(|a| format!("{a:?}")),
            "hp": hp.map(|h| h.fraction()), "dead": hp.is_some_and(|h| h.is_dead)}));
    }
    let coins = client.inventories().get(me).map_or(0, |inv| {
        inv.slots().flatten().filter(|i| format!("{:?}", i.item_definition_id()).contains("coins")).map(|i| i.amount() as u64).sum::<u64>()
    });
    let hp = client.current::<comp::Health>();
    let en = client.current::<comp::Energy>().map_or(0.0, |e| e.fraction());
    let mk: Vec<Value> = if tick % 300 < 10 {
        client.markers().map(|m| json!([m.wpos.x, m.wpos.y, format!("{:?}", m.kind)])).collect()
    } else {
        Vec::new()
    };
    let _ = TerrainChunkSize::RECT_SIZE;
    let ms = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64());
    out(json!({"t": "obs", "sent": ms, "hour": client.state().get_time_of_day() / 3600.0 % 24.0, "tick": tick, "time": time.0, "pos": pos.into_array(), "vel": vel.into_array(),
        "ground": on_ground, "wall": on_wall, "water": in_liquid, "hp": hp.as_ref().map(|h| h.fraction()),
        "dead": hp.is_some_and(|h| h.is_dead), "energy": en, "glide": client.is_gliding(), "h": h, "w": w, "teacher": teacher, "route": route,
        "seen": seen, "coins": coins, "map": mk,
        "state": client.current::<comp::CharacterState>().map(|c| format!("{c:?}").chars().take(18).collect::<String>())}));
}
