/* Neverball player that looks ahead in the game's own physics (GPL-2 or later, built together with Neverball 1.6.0's ball/game_server.c).
 *
 *   player LEVEL.sol --time 90 --coins 10 [--seed 1] [--straight] [--numbers a,b,c] [--out moves.bin] [--trace]
 *
 * It is the game's server without a window: the same step function, 90 steps a second. Before every tenth of a second it copies
 * the state, tries futures of about two seconds, and keeps the best. Only the tilt of the floor is controlled. */
#include "ball/game_server.c"
#include "fs.h"
#include "config.h"
#include "cmd.h"
#include "binary.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

/* ---- the parts of the program that are not needed without a window ---- */
static fs_file nbr;   /* the game's own replay file, written only with --moves */
void game_proxy_enq(const union cmd *c) { if (nbr) cmd_put(nbr, c); }
void game_proxy_clr(void) {}
int  hmd_stat(void) { return 0; }

/* ---- numbers that practice may change ---- */
enum { N_COIN, N_EDGE, N_SPEED, N_UP, N_BRAKE, N_TIME, N_CALM, N_NUM };
static double num[N_NUM] = { 6.0, 1.2, 0.25, 6.0, 0.7, 0.3, 1.0 };

/* ---- copy and restore the whole state ---- */
struct snap {
    struct game_tilt tilt; struct game_view view; struct input in;
    float view_k, view_time, view_fade, timer, jump_dt, jump_p[3], grow_orig, grow_goal, grow_t, grow_strt, ms;
    int coins, goal_e, jump_e, jump_b, status, grow, got_orig, grow_state;
    char *mem;
};
static size_t sz_pv, sz_mv, sz_hv, sz_xv, sz_uv;

static void snap_new(struct snap *s)
{
    sz_pv = vary.pc * sizeof *vary.pv; sz_mv = vary.mc * sizeof *vary.mv; sz_hv = vary.hc * sizeof *vary.hv;
    sz_xv = vary.xc * sizeof *vary.xv; sz_uv = vary.uc * sizeof *vary.uv;
    s->mem = malloc(sz_pv + sz_mv + sz_hv + sz_xv + sz_uv + 1);
}

static void blocks(struct snap *s, int save)
{
    char *m = s->mem;
#define B(p, n) do { if (n) { if (save) memcpy(m, p, n); else memcpy(p, m, n); m += n; } } while (0)
    B(vary.pv, sz_pv); B(vary.mv, sz_mv); B(vary.hv, sz_hv); B(vary.xv, sz_xv); B(vary.uv, sz_uv);
}

#define ALL(X) X(tilt) X(view) X(view_k) X(view_time) X(view_fade) X(timer) X(jump_dt) X(grow_orig) X(grow_goal) X(grow_t) X(grow_strt) \
    X(coins) X(goal_e) X(jump_e) X(jump_b) X(status) X(grow) X(got_orig) X(grow_state)
static void save(struct snap *s)
{
#define X(a) s->a = a;
    ALL(X)
#undef X
    s->in = input_current; memcpy(s->jump_p, jump_p, sizeof jump_p); s->ms = vary.ms_accum; blocks(s, 1);
}
static void load(struct snap *s)
{
#define X(a) a = s->a;
    ALL(X)
#undef X
    input_current = s->in; memcpy(jump_p, s->jump_p, sizeof jump_p); vary.ms_accum = s->ms; blocks(s, 0);
}

/* ---- one step of the game, with the tilt given as a direction in the world ---- */
static int need = 0;
static void step(float wx, float wz)      /* (wx, wz): where the ball should be pushed, length 0..1 */
{
    /* tilting about the view's right axis pushes the ball along the view direction, about the view direction to the side */
    float *R = view.e[0], *D = view.e[2];
    float r = wx * R[0] + wz * R[2], f = wx * D[0] + wz * D[2];
    game_set_ang(-ANGLE_BOUND * f, ANGLE_BOUND * r);
    game_server_iter(DT);
    if (!goal_e && coins >= need) game_set_goal();
}

/* ---- map of the floor ---- */
struct node { float y, ny, cost; int cx, cz, next, mov; };
static struct node *nd; static int nn, ncap;
static int *col, *wall, *tele, W, H; static float *pen; static float CELL = 0.125f, X0, Z0;
static float *field, *field2; static int *from, near_hv = -1, tcur; static float beyond; static int *rhead, *rnext, *rto; static float *rcost; static int re, recap;
static float br;

static int mapping;
static int add_node(int cx, int cz, float y, float ny)
{
    int i;
    for (i = col[cz * W + cx]; i >= 0; i = nd[i].next) if (fabsf(nd[i].y - y) < 0.08f) return i;
    if (nn == ncap) { ncap = ncap ? ncap * 2 : 65536; nd = realloc(nd, ncap * sizeof *nd); }
    nd[nn].y = y; nd[nn].ny = ny; nd[nn].cx = cx; nd[nn].cz = cz; nd[nn].cost = 1; nd[nn].mov = mapping; nd[nn].next = col[cz * W + cx];
    col[cz * W + cx] = nn;
    return nn++;
}
static void edge(int a, int b, float c)   /* from a to b */
{
    if (re == recap) { recap = recap ? recap * 2 : 1 << 20; rnext = realloc(rnext, recap * 4); rto = realloc(rto, recap * 4); rcost = realloc(rcost, recap * 4); }
    rto[re] = a; rcost[re] = c; rnext[re] = rhead[b]; rhead[b] = re++;
}

#define NOFF 160
static int offsets(int bi, float out[NOFF][3])  /* places a moving body visits */
{
    const struct b_body *bp = vary.base->bv + bi;
    int n = 0, pi = bp->pi, k, i;
    if (pi < 0) { memset(out[0], 0, 12); return 1; }
    for (k = 0; k < 14 && pi >= 0 && n < NOFF - 4; k++) {
        const struct b_path *p = vary.base->pv + pi, *q = vary.base->pv + p->pi;
        float d[3]; int m;
        v_sub(d, q->p, p->p);
        m = (int) (v_len(d) / 0.4f) + 1; if (m > 50) m = 50;
        for (i = 0; i < m && n < NOFF - 4; i++) { v_mad(out[n], p->p, d, (float) i / m); n++; }
        pi = p->pi;
        if (pi == bp->pi) break;
    }
    return n;
}

static int inside(const struct b_lump *lp, const float p[3], float r)
{
    int i;
    for (i = 0; i < lp->sc; i++) {
        const struct b_side *s = vary.base->sv + vary.base->iv[lp->s0 + i];
        if (v_dot(p, s->n) - s->d > r) return 0;
    }
    return lp->sc > 0;
}

static void build_map(void)
{
    struct s_base *b = vary.base;
    float lo[3] = { 1e9, 1e9, 1e9 }, hi[3] = { -1e9, -1e9, -1e9 }, off[NOFF][3], p[3];
    int bi, li, i, k, o, cx, cz, dx, dz;
    br = vary.uv->r;
    for (bi = 0; bi < b->bc; bi++) { int n = offsets(bi, off);
        for (o = 0; o < n; o++) for (li = 0; li < b->bv[bi].lc; li++) { struct b_lump *lp = b->lv + b->bv[bi].l0 + li; if (lp->fl & L_DETAIL) continue;
            for (i = 0; i < lp->vc; i++) { v_add(p, b->vv[b->iv[lp->v0 + i]].p, off[o]); for (k = 0; k < 3; k++) { lo[k] = MIN(lo[k], p[k]); hi[k] = MAX(hi[k], p[k]); } } } }
    X0 = lo[0] - 1; Z0 = lo[2] - 1;
    while ((hi[0] - lo[0] + 2) / CELL * ((hi[2] - lo[2] + 2) / CELL) > 1.2e5) CELL *= 1.25f;
    W = (int) ((hi[0] - lo[0] + 2) / CELL) + 1; H = (int) ((hi[2] - lo[2] + 2) / CELL) + 1;
    col = malloc(W * H * sizeof (int)); for (i = 0; i < W * H; i++) col[i] = -1;
    for (bi = 0; bi < b->bc; bi++) { int n = offsets(bi, off); mapping = n > 1;
        for (o = 0; o < n; o++) for (li = 0; li < b->bv[bi].lc; li++) {
            struct b_lump *lp = b->lv + b->bv[bi].l0 + li; float l[3] = { 1e9, 1e9, 1e9 }, h[3] = { -1e9, -1e9, -1e9 };
            if (lp->fl & L_DETAIL) continue;
            for (i = 0; i < lp->vc; i++) for (k = 0; k < 3; k++) { float v = b->vv[b->iv[lp->v0 + i]].p[k]; l[k] = MIN(l[k], v); h[k] = MAX(h[k], v); }
            for (i = 0; i < lp->sc; i++) { const struct b_side *s = b->sv + b->iv[lp->s0 + i]; if (s->n[1] < 0.5f) continue;
                for (cz = MAX(0, (int) ((l[2] + off[o][2] - Z0) / CELL)); cz < H && Z0 + cz * CELL <= h[2] + off[o][2]; cz++)
                    for (cx = MAX(0, (int) ((l[0] + off[o][0] - X0) / CELL)); cx < W && X0 + cx * CELL <= h[0] + off[o][0]; cx++) {
                        p[0] = X0 + (cx + 0.5f) * CELL - off[o][0]; p[2] = Z0 + (cz + 0.5f) * CELL - off[o][2];
                        p[1] = (s->d - s->n[0] * p[0] - s->n[2] * p[2]) / s->n[1];
                        if (inside(lp, p, 0.002f)) add_node(cx, cz, p[1] + off[o][1], s->n[1]);
                    } } } }
    /* places where the ball does not fit: a fixed block is in the way */
    { char *bad = calloc(nn, 1); int j;
      for (bi = 0; bi < b->bc; bi++) { if (b->bv[bi].pi >= 0) continue;
        for (li = 0; li < b->bv[bi].lc; li++) { struct b_lump *lp = b->lv + b->bv[bi].l0 + li; float l[3] = { 1e9, 1e9, 1e9 }, h[3] = { -1e9, -1e9, -1e9 };
            if (lp->fl & L_DETAIL) continue;
            for (i = 0; i < lp->vc; i++) for (k = 0; k < 3; k++) { float v = b->vv[b->iv[lp->v0 + i]].p[k]; l[k] = MIN(l[k], v); h[k] = MAX(h[k], v); }
            for (cz = MAX(0, (int) ((l[2] - br - Z0) / CELL)); cz < H && Z0 + cz * CELL <= h[2] + br; cz++)
                for (cx = MAX(0, (int) ((l[0] - br - X0) / CELL)); cx < W && X0 + cx * CELL <= h[0] + br; cx++)
                    for (j = col[cz * W + cx]; j >= 0; j = nd[j].next) {
                        if (bad[j] == 1 || nd[j].y > h[1] + 0.01f || nd[j].y + 2 * br / nd[j].ny < l[1]) continue;
                        p[0] = X0 + (cx + 0.5f) * CELL; p[2] = Z0 + (cz + 0.5f) * CELL; p[1] = nd[j].y + br / nd[j].ny + 0.03f;
                        if (inside(lp, p, br * 0.55f)) { if (h[1] - nd[j].y < 0.6f) { if (!bad[j]) bad[j] = 2; } else bad[j] = 1; }
                    } } }
      wall = malloc(W * H * sizeof (int)); for (i = 0; i < W * H; i++) wall[i] = -1;
      for (i = 0; i < W * H; i++) { int *q = col + i; while (*q >= 0) if (bad[*q] == 1) { int w = *q; *q = nd[w].next; nd[w].next = wall[i]; wall[i] = w; } else q = &nd[*q].next; }
      for (i = 0; i < nn; i++) if (bad[i] == 1) nd[i].ny = 0; else if (bad[i]) nd[i].cost = 15;   /* low ridge or step: possible, not nice */
      free(bad); }
    /* near an edge a step costs more */
    for (i = 0; i < nn; i++) { int miss = 0; if (nd[i].ny == 0) continue;
        for (dz = -2; dz <= 2; dz++) for (dx = -2; dx <= 2; dx++) { int es = MAX(1, (int) (0.25f / CELL + 0.5f)), x = nd[i].cx + dx * es, z = nd[i].cz + dz * es, j, ok = 0;
            if (x >= 0 && z >= 0 && x < W && z < H) for (j = col[z * W + x]; j >= 0; j = nd[j].next) if (fabsf(nd[j].y - nd[i].y) < 1.0f) ok = 1;
            miss += !ok; }
        nd[i].cost += num[N_EDGE] * miss / 12.0f; }
    tele = malloc(nn * sizeof (int)); for (i = 0; i < nn; i++) { tele[i] = -1;
        for (k = 0; k < vary.base->jc; k++) { struct b_jump *jp = vary.base->jv + k; float ax = X0 + (nd[i].cx + .5f) * CELL - jp->p[0], az = Z0 + (nd[i].cz + .5f) * CELL - jp->p[2];
            if (sqrtf(ax * ax + az * az) < MAX(CELL, jp->r - br) && fabsf(nd[i].y - jp->p[1]) < 1.0f) tele[i] = k; } }
    rhead = malloc(nn * sizeof (int)); field = malloc(nn * sizeof (float)); field2 = malloc(nn * sizeof (float)); from = malloc(nn * sizeof (int)); pen = calloc(nn, sizeof (float)); for (i = 0; i < nn; i++) rhead[i] = -1;
    for (i = 0; i < nn; i++) { if (nd[i].ny == 0) continue;
        if (nd[i].mov) { int j, up = -1;   /* a lift carries it up and down */
            for (j = col[nd[i].cz * W + nd[i].cx]; j >= 0; j = nd[j].next) if (nd[j].mov && nd[j].y > nd[i].y + 0.01f && (up < 0 || nd[j].y < nd[up].y)) up = j;
            if (up >= 0 && nd[up].y - nd[i].y < 0.6f) { edge(i, up, 1.5f * (nd[up].y - nd[i].y)); edge(up, i, 1.5f * (nd[up].y - nd[i].y)); } }
        for (dz = -1; dz <= 1; dz++) for (dx = -1; dx <= 1; dx++) { int x = nd[i].cx + dx, z = nd[i].cz + dz, j, below = -1, above = -1, hit = 0, r; float d = CELL * ((dx && dz) ? 1.414f : 1);
            if ((!dx && !dz) || x < 0 || z < 0 || x >= W || z >= H) continue;
            for (j = col[z * W + x]; j >= 0; j = nd[j].next) { float dy = nd[j].y - nd[i].y, ny = MIN(nd[i].ny, nd[j].ny), sl = sqrtf(1 - ny * ny) / ny;
                if (dy <= d * sl * 1.1f + 0.05f && dy >= -d * sl * 1.1f - 0.12f) { edge(i, j, d * (nd[i].cost + nd[j].cost) / 2 + (dy > 0 ? (MIN(nd[i].ny, nd[j].ny) < 0.88f ? 80 : num[N_UP]) * dy : 0.0f)); hit = 1; }
                else if (dy > 0 && dy < 1.3f) { if (above < 0 || nd[j].y < nd[above].y) above = j; }
                else if (dy < 0 && (below < 0 || nd[j].y > nd[below].y)) below = j; }
            if (hit) continue;
            for (r = 2; above < 0 && below < 0 && r <= (int) (br * 0.6f / CELL) + 2; r++) { int xx = nd[i].cx + dx * r, zz = nd[i].cz + dz * r; if (xx < 0 || zz < 0 || xx >= W || zz >= H) break;
                for (j = col[zz * W + xx]; j >= 0; j = nd[j].next) { float dy = nd[j].y - nd[i].y; if (dy > 0.05f && dy < 1.3f && (above < 0 || nd[j].y < nd[above].y)) above = j; } }
            if (above >= 0) edge(i, above, d * nd[i].cost + (nd[above].y - nd[i].y < 0.2f ? 12 : 50 + 30 * (nd[above].y - nd[i].y)));   /* up a step: with speed */
            for (j = wall[z * W + x]; j >= 0; j = nd[j].next) if (fabsf(nd[j].y - nd[i].y) < 0.6f) hit = 1;
            if (hit) continue;   /* a wall, not a gap */
            if (below >= 0) { float h = nd[i].y - nd[below].y; edge(i, below, d * nd[i].cost + (h < 0.6f ? 1 + h : 6 + 3 * h)); }   /* a big drop: no way back */
            else for (r = 2; r <= (int) (2.5f / CELL); r++) { /* over a gap */
                int xx = nd[i].cx + dx * r, zz = nd[i].cz + dz * r, t = -1; if (xx < 0 || zz < 0 || xx >= W || zz >= H) break;
                for (j = wall[zz * W + xx]; j >= 0; j = nd[j].next) if (fabsf(nd[j].y - nd[i].y) < 0.6f) hit = 1;
                if (hit) break;
                for (j = col[zz * W + xx]; j >= 0; j = nd[j].next) if (nd[j].y <= nd[i].y + 0.5f && (t < 0 || nd[j].y > nd[t].y)) t = j;
                if (t >= 0) { edge(i, t, d * r * 8 + 10.0f + (nd[t].y > nd[i].y ? 20 : -0.5f) * (nd[t].y - nd[i].y)); break; } }
        } }
}

static int floor_at(float x, float y, float z)   /* the floor under a point */
{
    int cx = (int) ((x - X0) / CELL), cz = (int) ((z - Z0) / CELL), j, t = -1;
    if (cx < 0 || cz < 0 || cx >= W || cz >= H) return -1;
    for (j = col[cz * W + cx]; j >= 0; j = nd[j].next) if (nd[j].y <= y + 0.3f && (t < 0 || nd[j].y > nd[t].y)) t = j;
    return t;
}

/* ---- way to the nearest target (Dijkstra, backwards from the targets) ---- */
static int *heap, hn, hcap, *hpos;
static void hup(int i) { int v = heap[i]; while (i && field[heap[(i - 1) / 2]] > field[v]) { heap[i] = heap[(i - 1) / 2]; hpos[heap[i]] = i; i = (i - 1) / 2; } heap[i] = v; hpos[v] = i; }
static void hdown(int i) { int v = heap[i], c; while ((c = 2 * i + 1) < hn) { if (c + 1 < hn && field[heap[c + 1]] < field[heap[c]]) c++; if (field[heap[c]] >= field[v]) break; heap[i] = heap[c]; hpos[heap[i]] = i; i = c; } heap[i] = v; hpos[v] = i; }
static void relax(int v, float d, int f) { if (d < field[v]) { from[v] = f; field[v] = d; if (hpos[v] < 0) { heap[hn] = v; hpos[v] = hn++; } hup(hpos[v]); } }

static float tg[600][3]; static int tn; static float tbase;
static void target(const float p[3], float r, float up, float down)
{
    int cx = (int) ((p[0] - X0) / CELL), cz = (int) ((p[2] - Z0) / CELL), R = MAX(1, (int) (r / CELL)), dx, dz, j;
    if (tn < 600) { v_cpy(tg[tn], p); tn++; }
    for (dz = -R; dz <= R; dz++) for (dx = -R; dx <= R; dx++) { int x = cx + dx, z = cz + dz, t = -1; if (x < 0 || z < 0 || x >= W || z >= H) continue;
        for (j = col[z * W + x]; j >= 0; j = nd[j].next) if (nd[j].y <= p[1] + up && nd[j].y > p[1] - down && (t < 0 || nd[j].y > nd[t].y)) t = j;
        if (t >= 0) relax(t, tbase + CELL * sqrtf(dx * dx + dz * dz), tcur); }
}

static int gated(const float q[3], float r)   /* a moving block stands on this place right now: a gate that a switch opens */
{
    int i, j, k, m; float o[3], x, z;
    for (i = 0; i < vary.bc; i++) { struct v_body *b = vary.bv + i; if (b->base->pi < 0) continue;
        sol_body_p(o, &vary, b, 0.0f);
        for (j = 0; j < b->base->lc; j++) { struct b_lump *lp = vary.base->lv + b->base->l0 + j; float l[3] = { 1e9, 1e9, 1e9 }, h[3] = { -1e9, -1e9, -1e9 }; if (lp->fl & L_DETAIL) continue;
            for (k = 0; k < lp->vc; k++) for (m = 0; m < 3; m++) { float v = vary.base->vv[vary.base->iv[lp->v0 + k]].p[m] + o[m]; l[m] = MIN(l[m], v); h[m] = MAX(h[m], v); }
            if (h[1] < q[1] + 0.08f || l[1] > q[1] + 0.48f) continue;
            x = CLAMP(l[0], q[0], h[0]) - q[0]; z = CLAMP(l[2], q[2], h[2]) - q[2]; if (x * x + z * z < r * r) return 1; } }
    return 0;
}
static int goal_gated(void) { int i, k = 0; for (i = 0; i < vary.base->zc; i++) k += !gated(vary.base->zv[i].p, vary.base->zv[i].r); return !k; }
static int free_switch(void) { int i; for (i = 0; i < vary.xc; i++) if (vary.xv[i].f == vary.xv[i].base->f && !gated(vary.xv[i].base->p, vary.xv[i].base->r)) return 1; return 0; }
static int sw_used[256]; static float tbase;   /* how often each switch was pressed: take another one next time */
static int goal_mode, sw_mode; static char ban[2000];
static void make_one(int skip)
{
    int i, e;
    if (!heap) { heap = malloc((nn + 1) * sizeof (int)); hpos = malloc((nn + 1) * sizeof (int)); }
    for (i = 0; i < nn; i++) { field[i] = 1e9; hpos[i] = -1; } hn = 0; tn = 0;
    int fr = sw_mode && free_switch();
    if (sw_mode) for (i = 0; i < vary.xc; i++) { if (vary.xv[i].f == vary.xv[i].base->f && !(fr && gated(vary.xv[i].base->p, vary.xv[i].base->r))) { tbase = 60 * MIN(3, sw_used[i & 255]); target(vary.xv[i].base->p, vary.xv[i].base->r * 0.5f, 0.3f, 1.5f); tbase = 0; } }
    else if (goal_mode) for (i = 0; i < vary.base->zc; i++) target(vary.base->zv[i].p, MAX(0.3f, vary.base->zv[i].r - br), 0.3f, 1.0f);
    else { int round; for (round = 0; round < 3 && !hn; round++) {   /* coins it can touch; then those it gave up on; then those that hang high */
            if (round == 1 && skip < 0) memset(ban, 0, sizeof ban);
            for (i = 0; i < vary.hc; i++) if (vary.hv[i].t == ITEM_COIN && i != skip && (i >= 2000 || !ban[i])) tcur = i, target(vary.hv[i].p, 0.25f, 0.2f, round < 2 ? 0.75f : 2.5f); } }
    for (;;) { int v; float d; 
        if (!hn) break;
        v = heap[0]; heap[0] = heap[--hn]; if (hn) { hpos[heap[0]] = 0; hdown(0); } hpos[v] = -2; d = field[v];
        for (e = rhead[v]; e >= 0; e = rnext[e]) if (hpos[rto[e]] != -2 && (tele[v] < 0 || tele[rto[e]] == tele[v])) relax(rto[e], d + rcost[e] + pen[rto[e]], from[v]);
        for (i = 0; i < vary.base->jc; i++) { struct b_jump *jp = vary.base->jv + i; int c, z, t = floor_at(jp->q[0], jp->q[1], jp->q[2]), R = (int) (jp->r / CELL) + 2;
            if (t != v) continue;   /* a teleporter that leads here: whoever rolls in from outside arrives here */
            for (z = (int) ((jp->p[2] - Z0) / CELL) - R; z <= (int) ((jp->p[2] - Z0) / CELL) + R; z++) for (c = (int) ((jp->p[0] - X0) / CELL) - R; c <= (int) ((jp->p[0] - X0) / CELL) + R; c++) {
                int k; if (c < 0 || z < 0 || c >= W || z >= H) continue;
                for (k = col[z * W + c]; k >= 0; k = nd[k].next) if (tele[k] == i) for (e = rhead[k]; e >= 0; e = rnext[e]) if (tele[rto[e]] != i && hpos[rto[e]] != -2) relax(rto[e], d + 2 + rcost[e], from[v]); } }
    }
}

/* the way to the nearest target, and the way that follows after it: so it does not stay at a coin it has taken */
static void make_field(void)
{
    int c = floor_at(vary.uv->p[0], vary.uv->p[1] - br, vary.uv->p[2]), gm = goal_mode, j, dx, dz; float *f, m = 1e9;
    make_one(-1); near_hv = -1; beyond = 0;
    if (sw_mode || goal_mode || c < 0 || field[c] > 1e8) return;
    near_hv = from[c]; { int k = tn; static float keep[600][3]; memcpy(keep, tg, sizeof tg);
    if (coins + vary.hv[near_hv].n >= need) goal_mode = 1;
    f = field; field = field2; make_one(near_hv); field2 = field; field = f; goal_mode = gm; memcpy(tg, keep, sizeof tg); tn = k; }
    for (dz = -2; dz <= 2; dz++) for (dx = -2; dx <= 2; dx++) { j = floor_at(vary.hv[near_hv].p[0] + dx * CELL, vary.hv[near_hv].p[1], vary.hv[near_hv].p[2] + dz * CELL); if (j >= 0) m = MIN(m, field2[j]); }
    if (m > 1e8) near_hv = -1; else beyond = m;
}

#define FAR 300
static float way(const float p[3], float *grad)     /* metres to go from here; 1e9: nothing below or no way */
{
    float best = 0, w = 0, g[2] = { 0, 0 }, fy = p[1] - vary.uv->r; int dx, dz, c = floor_at(p[0], fy, p[2]);
    float fx = (p[0] - X0) / CELL - 0.5f, fz = (p[2] - Z0) / CELL - 0.5f; int ix = (int) floorf(fx), iz = (int) floorf(fz);
    for (dz = 0; dz < 2; dz++) for (dx = 0; dx < 2; dx++) {
        float k = (dx ? fx - ix : 1 - fx + ix) * (dz ? fz - iz : 1 - fz + iz);
        int n = floor_at(X0 + (ix + dx + 0.5f) * CELL, fy, Z0 + (iz + dz + 0.5f) * CELL);
        if (n < 0 || field[n] > 1e8 || (c >= 0 && fabsf(nd[n].y - nd[c].y) > 0.6f)) continue;
        best += k * field[n]; w += k; }
    if (grad && c >= 0) { int R = (int) (0.75f / CELL + 0.5f); float m = field[c];
        for (dz = -R; dz <= R; dz++) for (dx = -R; dx <= R; dx++) { int n = floor_at(p[0] + dx * CELL, fy, p[2] + dz * CELL);
            if (n >= 0 && fabsf(nd[n].y - nd[c].y) < 1 && field[n] < m) { m = field[n]; g[0] = dx; g[1] = dz; } }
        grad[0] = g[0]; grad[1] = g[1]; }
    if (w > 0.01f) return best / w;
    if (c >= 0 && tn) { float m = 1e9; int i; for (i = 0; i < tn; i++) { float a = tg[i][0] - p[0], b = tg[i][2] - p[2], h = tg[i][1] - p[1]; m = MIN(m, sqrtf(a * a + b * b) + 2 * fabsf(h)); } return FAR + m; }   /* no known way: straight there */
    return 1e9f;
}

/* ---- looking ahead ---- */
#define SEG 4
struct plan { float a[SEG], m[SEG], t[SEG], sp, back, line, dx, dz, ox, oz, wait; };   /* wait: stand still first, for a bridge or a lift that is on its way */   /* line: a run-up, straight back and then full speed ahead along one line */   /* sp > 0: follow the route at this speed instead of fixed directions */
static struct snap now;
static unsigned rs = 1;
static double rnd(void) { rs = rs * 1664525u + 1013904223u; return (rs >> 8) / 16777216.0; }

static int horizon = 150;
static float follow_g[2];
static void on_line(const struct plan *p, int backwards, float *mx, float *mz)
{
    float s = backwards ? -1 : 1, lx = -p->dz, lz = p->dx, side = (vary.uv->p[0] - p->ox) * lx + (vary.uv->p[2] - p->oz) * lz, vs = vary.uv->v[0] * lx + vary.uv->v[2] * lz, c = CLAMP(-0.7f, -1.5f * side - 1.0f * vs, 0.7f), f = s * sqrtf(1 - c * c);
    *mx = f * p->dx + c * lx; *mz = f * p->dz + c * lz;
}
static int floor_at(float x, float y, float z);
static void ahead(float dist, float *dx, float *dz)   /* the direction of the route over the next metres */
{
    int c = floor_at(vary.uv->p[0], vary.uv->p[1] - br, vary.uv->p[2]), a, b, j, t, k; float x = vary.uv->p[0], z = vary.uv->p[2];
    for (k = 0; c >= 0 && k < (int) (dist / CELL); k++) { t = c; for (b = -1; b <= 1; b++) for (a = -1; a <= 1; a++) { int cx = nd[c].cx + a, cz = nd[c].cz + b; if (cx < 0 || cz < 0 || cx >= W || cz >= H) continue;
            for (j = col[cz * W + cx]; j >= 0; j = nd[j].next) if (fabsf(nd[j].y - nd[c].y) < 1 && field[j] < field[t]) t = j; } if (t == c) break; c = t; }
    *dx = *dz = 0; if (c >= 0) { x = X0 + (nd[c].cx + .5f) * CELL - x; z = Z0 + (nd[c].cz + .5f) * CELL - z; dist = sqrtf(x * x + z * z); if (dist > 0.3f) { *dx = x / dist; *dz = z / dist; } }
}
static void stand(float *mx, float *mz) { float x = -vary.uv->v[0] * 2, z = -vary.uv->v[2] * 2, q = sqrtf(x * x + z * z); if (q > 1) { x /= q; z /= q; } *mx = x; *mz = z; }   /* brake and stay */
static void follow(float sp, int fresh_look, float *mx, float *mz)   /* the tilt that follows the route at speed sp */
{
    float l, x, z, q;
    if (fresh_look) { follow_g[0] = follow_g[1] = 0; way(vary.uv->p, follow_g); }
    l = sqrtf(follow_g[0] * follow_g[0] + follow_g[1] * follow_g[1]);
    x = (l > 0 ? sp * follow_g[0] / l : 0) - vary.uv->v[0]; z = (l > 0 ? sp * follow_g[1] / l : 0) - vary.uv->v[2]; q = sqrtf(x * x + z * z); if (q > 1) { x /= q; z /= q; }
    *mx = x; *mz = z;
}
static long steps_done; static float last_mv[2];
static double calm_now = 1;   /* fades when it gets nowhere: calm hands must never be a reason to stand still */
static int pressed(void) { int i, k = 0; for (i = 0; i < vary.xc; i++) k += vary.xv[i].f != vary.xv[i].base->f; return k; }
static double future_(const struct plan *p, int *swapped)
{
    int sw0 = sw_mode ? pressed() : 0;
    int i, c0 = coins, k, took = 0, H = horizon; float *sw; double v = 0, w, turn = 0; int over = 0; float before = 1e9, t = 0, fx = 0, fz = 0; int moving; 
    if (p->back > 0) H = (int) (p->back * UPS) + 640;
    if (p->wait > 0) H = (int) (p->wait * UPS) + 270;
    for (i = 0; i < H && status == GAME_NONE; i++, t += DT) {
        if (!took && near_hv >= 0 && vary.hv[near_hv].t != ITEM_COIN) { took = 1; sw = field; field = field2; field2 = sw; }
        float s = t + 0.001f; for (k = 0; k < SEG - 1 && s > p->t[k]; k++) s -= p->t[k];
        if (p->line > 0) { if (i % 9 == 0) {
                if (over < 2 && i >= p->back * UPS) { int c = floor_at(vary.uv->p[0], vary.uv->p[1] - br, vary.uv->p[2]); float q = c >= 0 ? field[c] : 1e9f;   /* over the hard part? then calm again */
                    if (c >= 0 && q < 1e8 && before < 1e8 && before - q > 8) over = 1; if (c >= 0) before = q;
                    if (over == 1 && c >= 0 && nd[c].ny > 0.88f && vary.uv->p[1] - br - nd[c].y < 0.15f) over = 2, H = MIN(H, i + 200); }
                if (over == 2) follow(3, 1, &fx, &fz); else on_line(p, i < p->back * UPS, &fx, &fz); } step(fx, fz); }
        else if (p->sp > 0) { if (i % 9 == 0) { float ox = i ? fx : last_mv[0], oz = i ? fz : last_mv[1]; if (i < p->wait * UPS) stand(&fx, &fz); else follow(i < p->back * UPS ? -p->sp : p->sp, 1, &fx, &fz); turn += sqrtf((fx - ox) * (fx - ox) + (fz - oz) * (fz - oz)); } step(fx, fz); }
        else step(p->m[k] * cosf(p->a[k]), p->m[k] * sinf(p->a[k]));
        steps_done++;
        if (sw_mode && pressed() > sw0) { v += 40 - 4.0 * i / UPS; break; }   /* the wanted switch: calm hands must not stop it half a metre before */
        if (coins > c0) { int left = need - c0; if (left > 0) v += num[N_COIN] * MIN(5, MIN(left, coins - c0)) * (1 - 0.4 * i / H); c0 = coins; }   /* coins count only until the goal opens */
    }
    *swapped = took;
    v -= 0.5 * p->wait;
    if (p->line > 0) v -= 2 + p->back; else if (p->sp > 0) v -= calm_now * num[N_CALM] * 0.4 * turn;
    else { float x = last_mv[0], z = last_mv[1]; for (k = 0; k < SEG; k++) { float nx = p->m[k] * cosf(p->a[k]), nz = p->m[k] * sinf(p->a[k]); v -= calm_now * num[N_CALM] * (k ? 0.5 : 1) * sqrtf((nx - x) * (nx - x) + (nz - z) * (nz - z)); x = nx; z = nz; } }   /* calm hands */
    if (status == GAME_GOAL) return v + 5000 - num[N_TIME] * i;
    if (status != GAME_NONE) return v - 4000 + 0.5 * i;
    w = way(jump_b ? jump_p : vary.uv->p, NULL);
    if (w > 1e8) return v - (floor_at(vary.uv->p[0], vary.uv->p[1] - br, vary.uv->p[2]) >= 0 ? 300 : 3000);
    { int c = floor_at(vary.uv->p[0], vary.uv->p[1] - br, vary.uv->p[2]); moving = c >= 0 && nd[c].mov; }
    v -= took ? w : w + beyond;
    if (num[N_BRAKE] > 0) {   /* can it still stop, or does it fly off? */
        for (i = 0; i < (int) (num[N_BRAKE] * UPS) && status == GAME_NONE; i++) { float x = -vary.uv->v[0], z = -vary.uv->v[2], n = sqrtf(x * x + z * z); steps_done++;
            if (n > 1) { x /= n; z /= n; } step(x, z); }
        if (status == GAME_FALL || (status == GAME_NONE && !jump_b && way(vary.uv->p, NULL) > 1e8)) v -= moving ? 15 : 1000;
    }
    return v - num[N_SPEED] * 0.01 * v_len(vary.uv->v);
}

static double future(const struct plan *p)
{
    int t = 0; double v = future_(p, &t); if (t) { float *f = field; field = field2; field2 = f; } return v;
}

static float within(float lo, float x, float hi) { return x < lo ? lo : x > hi ? hi : x; }   /* a function: the macros MIN and MAX would throw the dice twice */
static float tenths(float t) { return 0.1f * (int) (within(0.1f, t, 3) * 10 + 0.5f); }   /* a part of a plan lasts whole decisions: what it tests is what it plays */
static void mutate(struct plan *p, double k)
{
    int i; if (p->line > 0) { float b = p->back + k * (rnd() - 0.5); p->back = b > 0 ? b : 0; return; } if (p->sp > 0) { p->sp *= 1 + k * (rnd() - 0.5); if (p->wait > 0) { p->wait = tenths(p->wait + k * (rnd() - 0.5)); } return; } for (i = 0; i < SEG; i++) { if (rnd() < 0.6) p->a[i] += k * (rnd() + rnd() - 1) * 2.5; if (rnd() < 0.4) p->m[i] = within(0, p->m[i] + k * (rnd() * 2 - 1), 1); if (rnd() < 0.3) p->t[i] = tenths(p->t[i] + k * (rnd() - 0.5)); }
}
static void fresh(struct plan *p, double dir)
{
    int i; p->sp = p->back = p->line = p->wait = 0; for (i = 0; i < SEG; i++) { p->a[i] = i && rnd() < 0.4 ? p->a[i - 1] : dir + (rnd() + rnd() + rnd() - 1.5) * 2.5; p->m[i] = rnd() < 0.6 ? 1 : rnd(); p->t[i] = tenths(0.15 + 0.7 * rnd()); }
}

int main(int ac, char **av)
{
    int i, T = 6000, seed = 1, straight = 0, trace = 0, tries = 60, every = 9, n = 0, lastc = -1, lastg = -1; const char *out = NULL, *moves = NULL, *replay = NULL, *shot = ""; FILE *fo = NULL;
    struct plan best = { { 0 } }; struct timespec a, b; double think = 0, worst = 0; int decisions = 0; double wild = 0; float stuck_w = 1e9; int stuck_n = 0, home_n = 0, goal_wait = 0; float home[3] = { 1e9, 1e9, 1e9 };
    for (i = 2; i < ac; i++) {
        if (!strcmp(av[i], "--time")) T = (int) (atof(av[++i]) * 100); else if (!strcmp(av[i], "--coins")) need = atoi(av[++i]);
        else if (!strcmp(av[i], "--seed")) seed = atoi(av[++i]); else if (!strcmp(av[i], "--straight")) straight = 1; else if (!strcmp(av[i], "--trace")) trace = 1;
        else if (!strcmp(av[i], "--tries")) tries = atoi(av[++i]); else if (!strcmp(av[i], "--horizon")) horizon = atoi(av[++i]); else if (!strcmp(av[i], "--out")) out = av[++i];
        else if (!strcmp(av[i], "--moves")) moves = av[++i]; else if (!strcmp(av[i], "--replay")) replay = av[++i]; else if (!strcmp(av[i], "--shot")) shot = av[++i];
        else if (!strcmp(av[i], "--numbers")) { char *s = strtok(av[++i], ","); int k = 0; while (s && k < N_NUM) { num[k++] = atof(s); s = strtok(NULL, ","); } } }
    rs = seed * 7919u + 17; fs_init(av[0]); fs_add_path("."); config_init(); if (getenv("VIEW")) { int va, vb, vc; if (sscanf(getenv("VIEW"), "%d,%d,%d", &va, &vb, &vc) == 3) { config_set_d(CONFIG_VIEW_DP, va); config_set_d(CONFIG_VIEW_DC, vb); config_set_d(CONFIG_VIEW_DZ, vc); } }   /* where the camera stands: no influence on the ball */
    if (replay) { /* header as in ball/demo.c */
        fs_set_write_dir("."); nbr = fs_open(replay, "w"); if (!nbr) { printf("{\"error\": \"cannot write\"}\n"); return 1; }
        put_index(nbr, (0xAF | (int) 0x4E << 8 | 0x42 << 16 | 0x52 << 24)); put_index(nbr, 9); put_index(nbr, 1); put_index(nbr, 0); put_index(nbr, 0); put_index(nbr, 3);
        put_string(nbr, "AI"); put_string(nbr, "2027-01-02T12:00:00"); put_string(nbr, shot); put_string(nbr, av[1]);
        put_index(nbr, T); put_index(nbr, need); put_index(nbr, 0); put_index(nbr, 0); put_index(nbr, 0); put_index(nbr, 0); }
    if (!game_server_init(av[1], T, need <= 0)) { printf("{\"error\": \"cannot load\"}\n"); return 1; }
    game_set_cam(CAM_3);   /* the calm camera: it never turns */
    if (moves) {   /* play the recorded tilts again, nothing else */
        FILE *m = fopen(moves, "rb"); float mv[2]; while (status == GAME_NONE && fread(mv, 4, 2, m) == 2) { step(mv[0], mv[1]); n++; } fclose(m);
        for (i = 0; replay && i < 150; i++) game_server_iter(DT);   /* let the ending be seen */
        if (nbr) { fs_seek(nbr, 8, SEEK_SET); put_index(nbr, T > 0 ? T - (int) (100 * n / 90.0) : (int) (100 * n / 90.0)); put_index(nbr, coins); put_index(nbr, status); fs_close(nbr); }
        printf("{\"done\": %d, \"seconds\": %.2f, \"coins\": %d, \"steps\": %d}\n", status == GAME_GOAL, n / 90.0, coins, n); return 0; }
    if (getenv("PUSHTEST")) { int d; struct snap q; snap_new(&q); save(&q); for (d = 0; d < 4; d++) { float x = d == 0 ? 1 : d == 1 ? -1 : 0, z = d == 2 ? 1 : d == 3 ? -1 : 0; for (i = 0; i < 60; i++) step(x, z);
            printf("push %+.0f %+.0f gives speed %+.2f %+.2f\n", x, z, vary.uv->v[0], vary.uv->v[2]); load(&q); } return 0; }
    clock_gettime(CLOCK_MONOTONIC, &a); build_map(); clock_gettime(CLOCK_MONOTONIC, &b);
    if (trace) fprintf(stderr, "map %d places, %d links, cell %.2f, %.2f s, ball %.2f\n", nn, re, CELL, b.tv_sec - a.tv_sec + (b.tv_nsec - a.tv_nsec) / 1e9, br);
    snap_new(&now); if (out) fo = fopen(out, "wb");
    /* a player at home needs a moment too: the first tries differ by a short random wait */
    for (i = 0; i < (int) (30 * rnd()); i++) { float z[2] = { 0, 0 }; step(0, 0); n++; if (fo) fwrite(z, 4, 2, fo); }
    while (status == GAME_NONE && n < 90 * 650) {
        float g[2] = { 0, 0 }, w, mv[2];
        if (coins != lastc || goal_e != lastg) { goal_mode = goal_e; sw_mode = 0; make_field(); lastc = coins; lastg = goal_e; stuck_w = 1e9; stuck_n = home_n = 0; }
        {   int i, k = 0; static int lastk = 0; static char was[256]; for (i = 0; i < vary.xc; i++) { int on = vary.xv[i].f != vary.xv[i].base->f; k += on; if (on && !was[i & 255]) sw_used[i & 255]++; was[i & 255] = on; }   /* a switch has just gone: use what it opened at once, it may close again */
            if (k > lastk && sw_mode) { goal_wait = 90 * 4; sw_mode = 0; make_field(); stuck_w = 1e9; stuck_n = 0; } lastk = k; }
        goal_wait -= every; w = way(vary.uv->p, g);
        {   float d[3]; v_sub(d, vary.uv->p, home); if (v_len(d) > 4) { v_cpy(home, vary.uv->p); home_n = 0; } else home_n += every; }   /* how long it has been around the same place, whatever the map says */
        if (w < stuck_w - 0.3f) { stuck_w = w; stuck_n = 0; } else stuck_n += every;
        if (!jump_b && vary.xc && ((w >= FAR && !sw_mode) || ((stuck_n > 90 * 12 || home_n > 90 * 15 || (goal_mode && goal_wait <= 0 && goal_gated() && free_switch())) && !sw_mode))) { sw_mode = 1; make_field(); stuck_w = 1e9; stuck_n = home_n = 0; if (trace) fprintf(stderr, "to a switch: way %.1f, targets %d\n", way(vary.uv->p, NULL), tn); if (way(vary.uv->p, NULL) >= FAR) { sw_mode = 0; make_field(); } w = way(vary.uv->p, g); }
        else if (sw_mode && (stuck_n > 90 * 6 || home_n > 90 * 15)) { sw_mode = 0; make_field(); stuck_w = 1e9; stuck_n = home_n = 0; }
        if (getenv("PATHOUT")) fprintf(stderr, "p %.2f %.2f %.2f\n", vary.uv->p[0], vary.uv->p[2], vary.uv->p[1]);
        if (trace && n % 900 < every) { fprintf(stderr, "gates: goal %d, switches", goal_gated()); for (i = 0; i < vary.xc; i++) fprintf(stderr, " %d%s@%.0f,%.0f", vary.xv[i].f != vary.xv[i].base->f, gated(vary.xv[i].base->p, vary.xv[i].base->r) ? "g" : "", vary.xv[i].base->p[0], vary.xv[i].base->p[2]); fprintf(stderr, "\n"); }
        if (trace && n % 90 < every) fprintf(stderr, "%5.1f s at %.1f %.1f %.1f speed %.1f coins %d/%d goal %d way %.1f sw %d\n", n / 90.0, vary.uv->p[0], vary.uv->p[1], vary.uv->p[2], v_len(vary.uv->v), coins, need, goal_e, w, sw_mode);
        if (((stuck_n >= 90 * 6 && w < 1.5f) || (home_n >= 90 * 12 && w < 4)) && near_hv >= 0 && near_hv < 2000 && !ban[near_hv]) { ban[near_hv] = 1; make_field(); stuck_n = 0; home_n = 90 * 6; stuck_w = w = way(vary.uv->p, g); }   /* give this coin up for now */
        if (stuck_n >= 90 * 5 && stuck_n % 450 < every && w < 1e8) {   /* this way does not work: make it expensive */
            int c = floor_at(vary.uv->p[0], vary.uv->p[1] - br, vary.uv->p[2]), R = (int) (1.25f / CELL) + 1, x, z, j;
            for (j = 0; c >= 0 && j < nn; j++) if (nd[j].mov && abs(nd[j].cx - nd[c].cx) < 3 / CELL && abs(nd[j].cz - nd[c].cz) < 3 / CELL && stuck_n < 90 * 25) c = -1;   /* a moving part is near: wait for it */
            if (c >= 0) for (z = nd[c].cz - R; z <= nd[c].cz + R; z++) for (x = nd[c].cx - R; x <= nd[c].cx + R; x++) if (x >= 0 && z >= 0 && x < W && z < H)
                for (j = col[z * W + x]; j >= 0; j = nd[j].next) if (fabsf(nd[j].y - nd[c].y) < 1 && !nd[j].mov && field[j] < field[c] + 0.5f) pen[j] += 12 * CELL;
            make_field(); stuck_w = way(vary.uv->p, g); w = stuck_w; }
        if (trace && stuck_n == 90 * 9) {   /* the way it believes in */
            int c = floor_at(vary.uv->p[0], vary.uv->p[1] - br, vary.uv->p[2]), k = 0;
            while (c >= 0 && field[c] > 0.1f && k++ < 60) { int q, e2, nx = -1; float bd = 1e9;
                fprintf(stderr, " (%.2f %.2f %.2f w%.1f)", X0 + (nd[c].cx + .5f) * CELL, nd[c].y, Z0 + (nd[c].cz + .5f) * CELL, field[c]);
                for (q = 0; q < nn; q++) { if (abs(nd[q].cx - nd[c].cx) > 12 || abs(nd[q].cz - nd[c].cz) > 12) continue;
                    for (e2 = rhead[q]; e2 >= 0; e2 = rnext[e2]) if (rto[e2] == c && field[q] + rcost[e2] < bd) { bd = field[q] + rcost[e2]; nx = q; } }
                c = nx; }
            fprintf(stderr, "\n"); }
        if (straight) {   /* the comparison: same route, calm speed, brakes, but never looks ahead */
            float l = sqrtf(g[0] * g[0] + g[1] * g[1]), sp = getenv("SPEED") ? atof(getenv("SPEED")) : 1.5f, tx = l ? sp * g[0] / l : 0, tz = l ? sp * g[1] / l : 0;
            for (i = 0; i < every && status == GAME_NONE; i++) { float ax = tx - vary.uv->v[0], az = tz - vary.uv->v[2], q = sqrtf(ax * ax + az * az); if (q > 1) { ax /= q; az /= q; } step(ax, az); n++; }
            continue; }
        clock_gettime(CLOCK_MONOTONIC, &a);
        calm_now = stuck_n > 180 ? 0 : 1 - stuck_n / 180.0;
        {   struct plan p, top = best; int k, usual = horizon; double v, vt, dir = atan2(g[1], g[0]); int wide = stuck_n > 90 * 4; save(&now); if (wide) horizon = horizon * 9 / 5;
            vt = future(&best) + 0.3; load(&now);
            static double was = 0; static struct plan wp; if (getenv("DBG2") && vt < -900 && was > -900) fprintf(stderr, "LOST %.2f s: was %.1f (sp %.1f line %.0f t %.2f %.2f m %.2f coins %d) now %.1f\n", n / 90.0, was, wp.sp, wp.line, wp.t[0], wp.t[1], wp.m[0], coins, vt);
            for (i = 0; i < tries * (wide ? 2 : 1) || (vt < -900 && i < tries * 5); i++) {   /* in danger it thinks harder */
                if (i < 8) { p.sp = 1 + 1.3f * i; p.back = p.line = p.wait = 0; }
                else if (home_n > 90 * 3 && i >= 20 && i < 38 && n % 27 < every) { static const float ws[6] = { 0.5, 1, 1.6, 2.4, 3.4, 4.6 }, ss[3] = { 1.5, 3, 6 }; p.back = p.line = 0; p.wait = ws[(i - 20) / 3]; p.sp = ss[i % 3]; } else if (stuck_n > 90 * 2 && i < 20 && n % 45 < every) { float q = ((i - 8) % 3 - 1) * 0.2f, dx, dz; ahead(4, &dx, &dz); if (dx == 0 && dz == 0) continue; p.sp = p.wait = 0; p.line = 1; p.back = 1.5f * ((i - 8) / 3); p.dx = dx * cosf(q) - dz * sinf(q); p.dz = dx * sinf(q) + dz * cosf(q); p.ox = vary.uv->p[0]; p.oz = vary.uv->p[2]; } else if (i < tries / 2 || (i >= tries * 2 && i % 2)) { fresh(&p, wide || i >= tries * 2 ? 6.283 * rnd() : dir); if (wide) for (k = 0; k < SEG; k++) p.t[k] = tenths(p.t[k] * 1.6f); } else { p = top; mutate(&p, i < tries * 3 / 4 ? 0.8 : 0.3); }
                v = future(&p); load(&now); if (v > vt) { vt = v; top = p; } }
            if (getenv("DBG") && n % 45 < every) fprintf(stderr, "dbg %.1f s best %.1f (sp %.1f line %.0f back %.1f) wide %d z %.1f y %.1f\n", n / 90.0, vt, top.sp, top.line, top.back, wide, vary.uv->p[2], vary.uv->p[1]);
            was = vt; wp = top; best = top; horizon = usual; }
        clock_gettime(CLOCK_MONOTONIC, &b); { double s = b.tv_sec - a.tv_sec + (b.tv_nsec - a.tv_nsec) / 1e9; think += s; decisions++; worst = MAX(worst, s); }
        if (best.line > 0) on_line(&best, best.back > 0, mv, mv + 1); else if (best.sp > 0 && best.wait > 0) stand(mv, mv + 1); else if (best.sp > 0) follow(best.back > 0 ? -best.sp : best.sp, 1, mv, mv + 1); else { mv[0] = best.m[0] * cosf(best.a[0]); mv[1] = best.m[0] * sinf(best.a[0]); }
        wild += sqrtf((mv[0] - last_mv[0]) * (mv[0] - last_mv[0]) + (mv[1] - last_mv[1]) * (mv[1] - last_mv[1])); last_mv[0] = mv[0]; last_mv[1] = mv[1];
        float guess[3] = { 0 }; if (getenv("DBG2")) { save(&now); for (i = 0; i < every; i++) step(mv[0], mv[1]); v_cpy(guess, vary.uv->p); for (; i < 120; i++) step(0.7f, 0.7f); load(&now); }
        for (i = 0; i < every && status == GAME_NONE; i++) { step(mv[0], mv[1]); n++; if (fo) fwrite(mv, 4, 2, fo); }
        if (getenv("DBG2") && (fabsf(guess[0] - vary.uv->p[0]) + fabsf(guess[1] - vary.uv->p[1]) + fabsf(guess[2] - vary.uv->p[2]) > 1e-5f)) fprintf(stderr, "WRONG %.2f s by %.5f %.5f %.5f\n", n / 90.0, guess[0] - vary.uv->p[0], guess[1] - vary.uv->p[1], guess[2] - vary.uv->p[2]);
        best.back = MAX(0, best.back - every * DT); best.wait = best.wait > every * DT + 0.01f ? best.wait - every * DT : 0; best.t[0] -= every * DT; if (best.t[0] <= 0.05f) { for (i = 0; i + 1 < SEG; i++) { best.a[i] = best.a[i + 1]; best.m[i] = best.m[i + 1]; best.t[i] = best.t[i + 1]; } best.t[SEG - 1] = 0.5f; }
    }
    if (fo) fclose(fo);
    if (getenv("MAPOUT")) { FILE *m = fopen(getenv("MAPOUT"), "w"); int c, j; for (c = 0; c < W * H; c++) { for (j = col[c]; j >= 0; j = nd[j].next) fprintf(m, "f %d %d %.2f %.1f\n", c % W, c / W, nd[j].y, field[j]); for (j = wall[c]; j >= 0; j = nd[j].next) fprintf(m, "w %d %d %.2f 0\n", c % W, c / W, nd[j].y); }
        fprintf(m, "o %f %f %f 0\n", X0, Z0, CELL); for (i = 0; i < vary.base->zc; i++) fprintf(m, "g %f %f %f 0\n", vary.base->zv[i].p[0], vary.base->zv[i].p[2], vary.base->zv[i].p[1]); fclose(m); }
    printf("{\"done\": %d, \"why\": \"%s\", \"seconds\": %.1f, \"coins\": %d, \"need\": %d, \"goal_open\": %d, \"think_ms\": %.1f, \"worst_ms\": %.1f, \"us_step\": %.2f, \"wild\": %.2f}\n", status == GAME_GOAL,
           status == GAME_GOAL ? "goal" : status == GAME_FALL ? "fell" : "time", n / 90.0, coins, need, goal_e, decisions ? 1000 * think / decisions : 0, worst * 1000, steps_done ? think * 1e6 / steps_done : 0, n ? wild * 90 / n : 0);
    return 0;
}
