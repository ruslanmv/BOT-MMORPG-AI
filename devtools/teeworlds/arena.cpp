// A duel inside the game's own server code (Teeworlds 0.7.5), without network: as fast as the computer allows.
// Gives what a fighter can see, takes what a player can press. Also holds the scripted opponent.
// Built by build.py. Only for local matches.
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <queue>
#include <random>
#include <string>
#include <vector>
#include <base/math.h>
#include <base/system.h>
#include <base/vmath.h>
#define private public
#define protected public
#include <engine/config.h>
#include <engine/console.h>
#include <engine/map.h>
#include <engine/server.h>
#include <engine/storage.h>
#include <engine/shared/config.h>
#include <game/server/entities/character.h>
#include <game/server/entities/pickup.h>
#include <game/server/entities/projectile.h>
#include <game/server/gamecontext.h>
#include <game/server/gamecontroller.h>
#include <game/server/player.h>
#undef private
#undef protected

static const float SIZE = 400, FAST = 15, RAY = 600, SEE_X = 800, SEE_Y = 450;
static const int RAYS = 24, WIDE = 31, HIGH = 19, NOBS = 28 + 3 * RAYS + 18 + 18 + 10 + 2 + WIDE * HIGH;

struct Net : IServer {
    int ids = 0;
    Net() { m_CurrentGameTick = 1, m_TickSpeed = SERVER_TICK_SPEED; }
    const char *ClientName(int i) const override { return i ? "b" : "a"; }
    const char *ClientClan(int) const override { return ""; }
    int ClientCountry(int) const override { return -1; }
    bool ClientIngame(int i) const override { return i < 2; }
    int GetClientInfo(int, CClientInfo *) const override { return 0; }
    void GetClientAddr(int, char *s, int) const override { *s = 0; }
    int GetClientVersion(int) const override { return 0x0705; }
    int SendMsg(CMsgPacker *, int, int) override { return 0; }
    void SetClientName(int, char const *) override {}
    void SetClientClan(int, char const *) override {}
    void SetClientCountry(int, int) override {}
    void SetClientScore(int, int) override {}
    int SnapNewID() override { return ids++ & 0x3fff; }
    void SnapFreeID(int) override {}
    void *SnapNewItem(int, int, int) override { return 0; }
    void SnapSetStaticsize(int, int) override {}
    void SetRconCID(int) override {}
    bool IsAuthed(int) const override { return false; }
    bool IsBanned(int) override { return false; }
    void Kick(int, const char *) override {}
    void DemoRecorder_HandleAutoStart() override {}
    bool DemoRecorder_IsRecording() override { return false; }
};

struct Disk : IStorage {
    void ListDirectory(int, const char *, FS_LISTDIR_CALLBACK, void *) override {}
    IOHANDLE OpenFile(const char *f, int flags, int, char *b, int n, FCheckCallback, const void *) override {
        if (b) str_copy(b, f, n);
        return io_open(f, flags);
    }
    bool ReadFile(const char *, int, void **, unsigned *) override { return false; }
    char *ReadFileStr(const char *, int) override { return 0; }
    bool FindFile(const char *, const char *, int, char *, int) override { return false; }
    bool FindFile(const char *, const char *, int, char *, int, const SHA256_DIGEST *, unsigned, unsigned) override { return false; }
    bool RemoveFile(const char *, int) override { return false; }
    bool RenameFile(const char *, const char *, int) override { return false; }
    bool CreateFolder(const char *, int) override { return false; }
    void GetCompletePath(int, const char *, char *b, unsigned) override { *b = 0; }
    bool GetHashAndSize(const char *, int, SHA256_DIGEST *, unsigned *, unsigned *) override { return false; }
};

static float cut(float v, float m = 2) { return std::max(-m, std::min(m, v)); }

struct Side {
    int fire = 0;
    float aim = 0;
    vec2 seen = vec2(0, 0);
    int seen_at = -100000;
    // the scripted fighter
    int way = 1, way_until = 0, hook_until = 0, plan_at = -1;
    float off = 0;
    int off_until = 0;
    std::vector<int> field;
    vec2 hook = vec2(0, -1), was = vec2(0, 0);
    int was_at = 0, free_until = 0, free_way = 1;
};

struct Arena {
    Net net;
    Disk disk;
    IKernel *kernel;
    IEngineMap *map;
    IConsole *console;
    IConfigManager *config;
    CGameContext *game;
    Side side[2];
    std::mt19937 rng;
    int width, height;
    std::vector<int> drop;  // tiles down to the floor; 99 = no floor: a pit or spikes
    float skill_noise = 0.06f;
    int skill_slow = 0;

    Arena(const char *file, int seed) : rng(seed) {
        kernel = IKernel::Create();
        map = CreateEngineMap();
        console = CreateConsole(CFGFLAG_SERVER);
        config = CreateConfigManager();
        kernel->RegisterInterface(static_cast<IServer *>(&net));
        kernel->RegisterInterface(static_cast<IStorage *>(&disk));
        kernel->RegisterInterface(map);
        kernel->RegisterInterface(static_cast<IMap *>(map));
        kernel->RegisterInterface(console);
        kernel->RegisterInterface(config);
        config->Init(CFGFLAG_SERVER);
        CConfig *c = config->Values();
        c->m_SvWarmup = 0, c->m_SvCountdown = 0, c->m_SvScorelimit = 0, c->m_SvTimelimit = 0;
        c->m_SvInactiveKickTime = 0, c->m_SvPlayerReadyMode = 0;
        str_copy(c->m_SvGametype, "dm", sizeof(c->m_SvGametype));
        if (!map->Load(file, &disk)) throw std::runtime_error("map");
        srand(seed);
        game = static_cast<CGameContext *>(CreateGameServer());
        kernel->RegisterInterface(static_cast<IGameServer *>(game));
        game->OnInit();
        for (int i = 0; i < 2; ++i) {
            game->OnClientConnected(i, false);
            game->m_apPlayers[i]->m_IsReadyToEnter = true;
            game->OnClientEnter(i);
        }
        width = game->Collision()->GetWidth(), height = game->Collision()->GetHeight();
        drop.assign(width * height, 99);
        for (int x = 0; x < width; ++x)
            for (int y = height - 2; y >= 0; --y) {
                const int k = wall()->GetCollisionAt(x * 32 + 16, y * 32 + 48);
                drop[y * width + x] = k & 2 ? 99 : k & 1 ? 0 : std::min(99, drop[(y + 1) * width + x] + 1);
            }
    }
    float u(float a, float b) { return std::uniform_real_distribution<float>(a, b)(rng); }
    CCharacter *who(int i) { return game->GetPlayerChar(i); }
    CCollision *wall() { return game->Collision(); }
    bool clear(vec2 a, vec2 b) { return !wall()->IntersectLine(a, b, 0, 0); }

    void reset() {  // a new match in the same arena
        for (int i = 0; i < 2; ++i) {
            CPlayer *q = game->m_apPlayers[i];
            q->KillCharacter(), q->m_Score = 0, q->Respawn(), q->m_RespawnTick = net.Tick();
            side[i].seen_at = -100000;
        }
        game->m_World.m_ResetRequested = true;
    }

    // act: direction -1..1, jump, hook, fire, weapon (-1 keep, 0..4), angle of the aim
    void tick(const float *act) {
        net.m_CurrentGameTick++;
        for (int i = 0; i < 2; ++i) {
            const float *a = act + 6 * i;
            CNetObj_PlayerInput in;
            mem_zero(&in, sizeof(in));
            in.m_Direction = a[0] < -0.5f ? -1 : a[0] > 0.5f;
            in.m_Jump = a[1] > 0.5f, in.m_Hook = a[2] > 0.5f;
            side[i].aim = a[5];
            in.m_TargetX = (int)(std::cos(a[5]) * 1000), in.m_TargetY = (int)(std::sin(a[5]) * 1000);
            if (!in.m_TargetX && !in.m_TargetY) in.m_TargetY = -1;
            if (a[3] > 0.5f) side[i].fire++;  // one click: press, let go, press
            else side[i].fire += side[i].fire & 1;
            in.m_Fire = side[i].fire & 63;
            in.m_WantedWeapon = a[4] < -0.5f ? 0 : 1 + (int)(a[4] + 0.5f);
            game->OnClientDirectInput(i, &in);
            game->OnClientPredictedInput(i, &in);
        }
        game->OnTick();
        game->OnPostSnap();
        for (int i = 0; i < 2; ++i) {
            CCharacter *me = who(i), *you = who(1 - i);
            if (!me) side[i].seen_at = -100000;
            if (me && you && visible(me, you)) side[i].seen = you->m_Pos, side[i].seen_at = net.Tick();
        }
    }
    bool visible(CCharacter *me, CCharacter *you) {
        vec2 d = you->m_Pos - me->m_Pos;
        return std::fabs(d.x) < SEE_X && std::fabs(d.y) < SEE_Y && clear(me->m_Pos, you->m_Pos);
    }

    void look(int i, float *o) {
        std::memset(o, 0, sizeof(float) * NOBS);
        CCharacter *me = who(i), *you = who(1 - i);
        if (!me) return;
        auto &c = me->m_Core;
        const vec2 p = me->m_Pos;
        float *q = o;
        *q++ = 1;
        *q++ = cut(c.m_Vel.x / FAST), *q++ = cut(c.m_Vel.y / FAST);
        *q++ = me->IsGrounded(), *q++ = !(c.m_Jumped & 2), *q++ = c.m_Jumped & 1;
        *q++ = me->m_Health / 10.f, *q++ = me->m_Armor / 10.f;
        for (int w = 0; w < 6; ++w) *q++ = me->m_ActiveWeapon == w;
        for (int w = 1; w < 5; ++w) *q++ = me->m_aWeapons[w].m_Got ? std::max(0, me->m_aWeapons[w].m_Ammo) / 10.f : -0.2f;
        *q++ = me->m_ReloadTimer / 25.f;
        *q++ = c.m_HookState == HOOK_FLYING, *q++ = c.m_HookState == HOOK_GRABBED && c.m_HookedPlayer < 0;
        *q++ = c.m_HookState == HOOK_GRABBED && c.m_HookedPlayer >= 0;
        const bool out = c.m_HookState > 0;
        *q++ = out ? cut((c.m_HookPos.x - p.x) / SIZE) : 0, *q++ = out ? cut((c.m_HookPos.y - p.y) / SIZE) : 0;
        *q++ = you && you->m_Core.m_HookedPlayer == i;
        *q++ = std::cos(side[i].aim), *q++ = std::sin(side[i].aim);
        *q++ = cut((game->m_apPlayers[i]->m_Score - game->m_apPlayers[1 - i]->m_Score) / 5.f);
        q = o + 28;
        for (int r = 0; r < RAYS; ++r) {
            const float a = 2 * pi * r / RAYS, dx = std::cos(a) * 8, dy = std::sin(a) * 8;
            float x = p.x, y = p.y;
            int k = 0, hit = 0;
            for (; k < (int)RAY / 8; ++k) {
                x += dx, y += dy;
                hit = wall()->GetCollisionAt(x, y);
                if (hit & 3) break;
            }
            *q++ = 1 - k * 8 / RAY, *q++ = (hit & 2) != 0, *q++ = (hit & 1) && !(hit & 4) && k * 8 < 370;
        }
        // the map around the player, as far as the screen shows it: where in its tile it stands, then tile by tile
        const int tx = (int)(p.x / 32), ty = (int)(p.y / 32);
        float *z = o + NOBS - WIDE * HIGH;
        z[-2] = p.x / 32 - tx - 0.5f, z[-1] = p.y / 32 - ty - 0.5f;
        for (int y = ty - HIGH / 2; y <= ty + HIGH / 2; ++y)
            for (int x = tx - WIDE / 2; x <= tx + WIDE / 2; ++x) {
                const int k = x < 0 || y < 0 || x >= width || y >= height ? 1 : wall()->GetCollisionAt(x * 32 + 16, y * 32 + 16);
                *z++ = k & 2 ? 2 : !(k & 1) ? 0 : k & 4 ? 3 : 1;
            }
        // the opponent: now, or where it was last seen
        const int ago = net.Tick() - side[i].seen_at;
        if (you && ago == 0) {
            vec2 d = you->m_Pos - p;
            const float l = length(d) + 1e-3f;
            *q++ = 1, *q++ = cut(d.x / SIZE), *q++ = cut(d.y / SIZE), *q++ = d.x / l, *q++ = d.y / l, *q++ = cut(l / SIZE);
            *q++ = cut(you->m_Core.m_Vel.x / FAST), *q++ = cut(you->m_Core.m_Vel.y / FAST), *q++ = you->IsGrounded();
            for (int w = 0; w < 6; ++w) *q++ = you->m_ActiveWeapon == w;
        } else q += 15;
        if (ago < 500) {
            vec2 d = side[i].seen - p;
            *q++ = std::exp(-ago / 100.f), *q++ = cut(d.x / SIZE), *q++ = cut(d.y / SIZE);
        } else q += 3;
        // the nearest thing of each kind on the screen
        float best[6];
        for (auto &b : best) b = 1e9;
        for (CEntity *e = game->m_World.FindFirst(CGameWorld::ENTTYPE_PICKUP); e; e = e->TypeNext()) {
            auto *k = static_cast<CPickup *>(e);
            vec2 d = k->m_Pos - p;
            const int t = k->m_Type == PICKUP_HEALTH ? 0 : k->m_Type == PICKUP_ARMOR ? 1 : k->m_Type == PICKUP_SHOTGUN ? 2
                : k->m_Type == PICKUP_GRENADE ? 3 : k->m_Type == PICKUP_LASER ? 4 : k->m_Type == PICKUP_NINJA ? 5 : -1;
            if (t < 0 || k->m_SpawnTick > 0 || std::fabs(d.x) > SEE_X || std::fabs(d.y) > SEE_Y || length(d) > best[t]) continue;
            best[t] = length(d), q[3 * t] = 1, q[3 * t + 1] = cut(d.x / SIZE), q[3 * t + 2] = cut(d.y / SIZE);
        }
        q += 18;
        float near[2] = {1e9, 1e9};
        for (CEntity *e = game->m_World.FindFirst(CGameWorld::ENTTYPE_PROJECTILE); e; e = e->TypeNext()) {
            auto *k = static_cast<CProjectile *>(e);
            const float t = (net.Tick() - k->m_StartTick) / 50.f;
            vec2 a = k->GetPos(t), b = k->GetPos(t + 0.02f), d = a - p;
            if (k->m_Owner == i || length(d) > 500 || !clear(p, a)) continue;
            const float l = length(d);
            const int s = l < near[0] ? 0 : l < near[1] ? 1 : 2;
            if (s == 2) continue;
            if (s == 0) std::memcpy(q + 5, q, 5 * sizeof(float)), near[1] = near[0];
            near[s] = l;
            float *z = q + 5 * s;
            z[0] = 1, z[1] = cut(d.x / SIZE), z[2] = cut(d.y / SIZE), z[3] = cut((b.x - a.x) / 40), z[4] = cut((b.y - a.y) / 40);
        }
    }

    // ---- the scripted fighter: knows the whole map, like a player who has played it often ----
    int tile(vec2 p) { return std::max(0, std::min(height - 1, (int)(p.y / 32))) * width + std::max(0, std::min(width - 1, (int)(p.x / 32))); }
    bool open(int x, int y) { return x >= 0 && y >= 0 && x < width && y < height && !(wall()->GetCollisionAt(x * 32 + 16, y * 32 + 16) & 3); }
    void spread(Side &s, vec2 goal) {
        s.field.assign(width * height, 1 << 29);
        using Item = std::pair<int, int>;
        std::priority_queue<Item, std::vector<Item>, std::greater<Item>> todo;
        s.field[tile(goal)] = 0, todo.push({0, tile(goal)});
        while (!todo.empty()) {
            const auto [cost, at] = todo.top();
            todo.pop();
            if (cost > s.field[at]) continue;
            const int x = at % width, y = at / width;
            const int step[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
            for (auto &d : step) {
                const int nx = x + d[0], ny = y + d[1], n = ny * width + nx;
                if (!open(nx, ny)) continue;
                const int c = cost + (drop[n] >= 99 ? 12 : drop[n] > 5 ? 3 : 1);
                if (c < s.field[n]) s.field[n] = c, todo.push({c, n});
            }
        }
    }
    bool lead(CCharacter *me, CCharacter *you, int weapon, float &angle) {
        auto &t = *game->Tuning();
        float speed = 1e6, bend = 0, life = 1;
        if (weapon == WEAPON_GUN) speed = t.m_GunSpeed, bend = t.m_GunCurvature, life = t.m_GunLifetime;
        if (weapon == WEAPON_SHOTGUN) speed = t.m_ShotgunSpeed, bend = t.m_ShotgunCurvature, life = t.m_ShotgunLifetime;
        if (weapon == WEAPON_GRENADE) speed = t.m_GrenadeSpeed, bend = t.m_GrenadeCurvature, life = t.m_GrenadeLifetime;
        const vec2 p = me->m_Pos, e = you->m_Pos, v = you->m_Core.m_Vel;
        const bool air = !you->IsGrounded();
        float time = length(e - p) / speed;
        vec2 to = e;
        for (int k = 0; k < 6; ++k) {
            const float n = time * 50;
            to = e + vec2(v.x * n, air ? v.y * n + 0.25f * n * n : 0);
            vec2 hit;
            if (wall()->IntersectLine(e, to, 0, &hit)) to = hit;
            to.y -= bend / 10000 * (time * speed) * (time * speed);
            time = length(to - p) / speed;
        }
        angle = std::atan2(to.y - p.y, to.x - p.x);
        if (weapon == WEAPON_HAMMER) return length(e - p) < 55;
        if (weapon == WEAPON_LASER) return length(e - p) < 780;
        if (time > life) return false;
        for (float s = 0.04f; s < time; s += 0.04f) {  // is the way of the shot free?
            vec2 a = CalcPos(p, vec2(std::cos(angle), std::sin(angle)), bend, speed, s);
            if (wall()->CheckPoint(a)) return length(a - e) < 90 && weapon == WEAPON_GRENADE;
        }
        return true;
    }
    void script(int i, float *a, bool lesson = false) {  // lesson: fire = "this shot is good", also while reloading
        Side &s = side[i];
        CCharacter *me = who(i), *you = who(1 - i);
        a[0] = a[1] = a[2] = a[3] = 0, a[4] = -1, a[5] = s.aim;
        if (!me) return;
        const int now = net.Tick();
        const vec2 p = me->m_Pos;
        auto &c = me->m_Core;
        const bool see = you && visible(me, you);
        if (now >= s.plan_at) {
            s.plan_at = now + 10;
            vec2 goal = you ? you->m_Pos : p;
            const bool weak = me->m_Health + me->m_Armor < 6;
            const bool armed = (me->m_aWeapons[2].m_Ammo > 0) + (me->m_aWeapons[3].m_Ammo > 0) + (me->m_aWeapons[4].m_Ammo > 0);
            if (weak || !armed) {
                float best = weak ? 1100 : 700;
                for (CEntity *e = game->m_World.FindFirst(CGameWorld::ENTTYPE_PICKUP); e; e = e->TypeNext()) {
                    auto *k = static_cast<CPickup *>(e);
                    const bool heal = k->m_Type == PICKUP_HEALTH || k->m_Type == PICKUP_ARMOR;
                    if (k->m_SpawnTick > 0 || k->m_Type == PICKUP_GUN || k->m_Type == PICKUP_HAMMER || (weak && !heal) || (!weak && heal)) continue;
                    if (length(k->m_Pos - p) < best) best = length(k->m_Pos - p), goal = k->m_Pos;
                }
            }
            spread(s, goal);
        }
        // stuck for two seconds: go somewhere else for a moment
        if (length(p - s.was) > 70) s.was = p, s.was_at = now;
        if (now - s.was_at > 100) s.free_until = now + 30 + rng() % 60, s.free_way = rng() % 2 ? 1 : -1, s.was_at = now;
        // the next place on the way
        int at = tile(p);
        vec2 next = p;
        for (int k = 0; k < 7; ++k) {
            int best = at;
            for (int d : {1, -1, width, -width})
                if (at + d >= 0 && at + d < width * height && s.field[at + d] < s.field[best]) best = at + d;
            if (best == at) break;
            vec2 m(best % width * 32 + 16, best / width * 32 + 16);
            if (k > 1 && !clear(p, m)) break;
            at = best, next = m;
        }
        const vec2 d = next - p;
        if (now >= s.way_until) s.way = rng() % 3 ? (rng() % 2 ? 1 : -1) : 0, s.way_until = now + 10 + rng() % 25;
        const float far = you ? length(you->m_Pos - p) : 1e9;
        const bool fight = see && far < 450;
        a[0] = fight && far > 60 ? s.way : std::fabs(d.x) > 10 ? (d.x > 0 ? 1 : -1) : 0;
        const bool loose = now < s.free_until;
        if (loose) a[0] = s.free_way;
        const int dir = (int)a[0];
        const bool ground = me->IsGrounded();
        const bool blocked = dir && wall()->CheckPoint(p.x + dir * 24, p.y + 8);
        const bool up = d.y < -24 || blocked || (fight && rng() % 40 == 0) || (loose && rng() % 12 == 0);
        if (up && !(c.m_Jumped & 1) && (ground || (!(c.m_Jumped & 2) && c.m_Vel.y > 1))) a[1] = 1;
        for (int k = 1; dir && k < 5; ++k)  // never walk into spikes
            if (wall()->GetCollisionAt(p.x + dir * 28 * k, p.y + 20 + 16 * (k > 2)) & 2) { a[0] = -dir; if (ground) a[1] = !(c.m_Jumped & 1); break; }
        // no floor below: back to where there is one, or jump over if it is a short way
        const int here = tile(p);
        bool rescue = false;
        if (drop[here] >= 99) {
            int best = 0;
            for (int k = 1; k < 14 && !best; ++k)
                for (int w : {dir ? dir : 1, dir ? -dir : -1})
                    if (!best && open(here % width + w * k, here / width) && drop[here + w * k] < 99) best = w * k;
            if (best) a[0] = best > 0 ? 1 : -1;
            if (c.m_Vel.y > 2 && !(c.m_Jumped & 3)) a[1] = 1;
            if (c.m_Vel.y > 4) {
                rescue = true;
                if (c.m_HookState == HOOK_IDLE) {
                    float far = 1e9;
                    for (int k = -6; k <= 6; ++k) {
                        const float b = -pi / 2 + k * 0.2f;
                        vec2 h(std::cos(b), std::sin(b)), hit;
                        const int w = wall()->IntersectLine(p, p + h * 370, &hit, 0);
                        if (!w || (w & 6)) continue;
                        const float l = length(hit - p) - (best && h.x * best > 0 ? 100 : 0);
                        if (l < far) far = l, s.hook = h, s.hook_until = now + 40;
                    }
                }
            }
        } else if (ground && dir) {
            bool pit = false, over = false;
            for (int k = 1; k < 9; ++k) {
                const int n = here + dir * k;
                if (!open(here % width + dir * k, here / width)) break;
                if (drop[n] >= 99) pit |= k < 3;
                else if (pit) { over = true; break; }
            }
            if (pit && over && !fight) a[1] = !(c.m_Jumped & 1);
            else if (pit) a[0] = -dir, s.way = -dir;
        }
        // swing up with the hook
        if (c.m_HookState == HOOK_IDLE && now >= s.hook_until && d.y < -60 && !see && !rescue) {
            float best = 1e9;
            for (int k = -4; k <= 4; ++k) {
                const float b = -pi / 2 + k * 0.2f;
                vec2 h(std::cos(b), std::sin(b)), hit;
                const int w = wall()->IntersectLine(p, p + h * 360, &hit, 0);
                if (!w || (w & 4) || (w & 2)) continue;
                const float off = std::fabs(b - std::atan2(d.y, d.x)) + length(hit - p) / 2000;
                if (off < best && hit.y < p.y - 60) best = off, s.hook = h;
            }
            if (best < 1e9) s.hook_until = now + 45;
        }
        const bool swing = now < s.hook_until && c.m_HookState != HOOK_RETRACTED && (rescue || !(d.y > 20 && c.m_HookState == HOOK_GRABBED));
        a[2] = swing;
        if (swing && c.m_HookState == HOOK_IDLE) { a[5] = std::atan2(s.hook.y, s.hook.x); return; }
        if (!see) { a[5] = s.seen_at > 0 ? std::atan2(s.seen.y - p.y, s.seen.x - p.x) : s.aim; return; }
        int weapon = WEAPON_GUN;
        auto has = [&](int w) { return me->m_aWeapons[w].m_Got && me->m_aWeapons[w].m_Ammo != 0; };
        if (far < 50) weapon = WEAPON_HAMMER;
        else if (far < 260 && has(WEAPON_SHOTGUN)) weapon = WEAPON_SHOTGUN;
        else if (has(WEAPON_LASER)) weapon = WEAPON_LASER;
        else if (far > 140 && has(WEAPON_GRENADE)) weapon = WEAPON_GRENADE;
        else if (!has(WEAPON_GUN)) weapon = has(WEAPON_SHOTGUN) ? WEAPON_SHOTGUN : WEAPON_HAMMER;
        a[4] = weapon;
        float angle;
        const bool good = lead(me, you, weapon, angle);
        if (now >= s.off_until) s.off = std::normal_distribution<float>(0, skill_noise)(rng), s.off_until = now + 8;
        a[5] = angle + s.off;
        a[3] = good && me->m_ActiveWeapon == weapon && (lesson || me->m_ReloadTimer == 0) && (!skill_slow || (int)(rng() % 100) >= skill_slow);
    }
};

extern "C" {
int tw_size() { return NOBS; }
void *tw_new(const char *map, int seed) {
    try { return new Arena(map, seed); } catch (...) { return 0; }
}
void tw_free(void *h) { delete static_cast<Arena *>(h); }  // the game itself keeps a little memory: one process per long run
void tw_script(void *h, float noise, int slow) { static_cast<Arena *>(h)->skill_noise = noise, static_cast<Arena *>(h)->skill_slow = slow; }
// mode of each side: 0 = act is given and held, 1 = the scripted fighter decides every tick
// told: for each side points, health+armour, x, y, alive, damage taken and deaths are worked out in Python
void tw_step(void *h, const float *act, const int *mode, int ticks, float *obs, float *told) {
    auto &g = *static_cast<Arena *>(h);
    float a[12];
    std::memcpy(a, act, sizeof(a));
    for (int t = 0; t < ticks; ++t) {
        for (int i = 0; i < 2; ++i) if (mode[i]) g.script(i, a + 6 * i);
        g.tick(a);
    }
    for (int i = 0; i < 2; ++i) {
        if (obs) g.look(i, obs + i * NOBS);
        CCharacter *c = g.who(i);
        float *o = told + 6 * i;
        o[0] = g.game->m_apPlayers[i]->m_Score, o[1] = c ? c->m_Health + c->m_Armor : 0;
        o[2] = c ? c->m_Pos.x : 0, o[3] = c ? c->m_Pos.y : 0, o[4] = c != 0, o[5] = g.side[i].seen_at == g.net.Tick();
    }
}
void tw_ask_script(void *h, int i, float *a) { static_cast<Arena *>(h)->script(i, a, true); }
void tw_reset(void *h) { static_cast<Arena *>(h)->reset(); }
}
