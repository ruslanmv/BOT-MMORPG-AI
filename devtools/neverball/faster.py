"""Make a faster copy of the game's collision code: blocks that the ball cannot reach within the step are skipped. Same results.

python faster.py share/solid_sim_sol.c OUT.c
"""

import sys
from pathlib import Path

s = Path(sys.argv[1]).read_text()
a = "    /* Short circuit a non-solid lump. */"
assert s.count(a) == 1
s = s.replace(
    a,
    """    {   /* too far away to touch within dt */
        static const struct s_base *of; static float (*box)[6]; static int had; int k, li = (int) (lp - base->lv);
        if (of != base || had != base->lc) { int l; of = base; had = base->lc; free(box); box = malloc((had + 1) * sizeof *box);
            for (l = 0; l < had; l++) { const struct b_lump *q = base->lv + l; for (k = 0; k < 3; k++) { box[l][k] = 1e9f; box[l][3 + k] = -1e9f; }
                for (i = 0; i < q->vc; i++) for (k = 0; k < 3; k++) { float c = base->vv[base->iv[q->v0 + i]].p[k]; if (c < box[l][k]) box[l][k] = c; if (c > box[l][3 + k]) box[l][3 + k] = c; } } }
        for (k = 0; k < 3; k++) { float c = up->p[k] - o[k], m = up->r + (fabsf(up->v[k]) + fabsf(w[k])) * dt + 0.02f; if (c + m < box[li][k] || c - m > box[li][3 + k]) return t; }
    }

"""
    + a,
)
b = """    sol_body_e(E, vary, bp, 0.0f);
"""
i = s.index("static float sol_test_body(")
assert s[i:].count(b) == 1
j = s.index(b, i) + len(b)
s = (
    s[:j]
    + """
    {   /* the whole moving part is too far away */
        static const struct s_base *of; static float (*box)[7]; static int had; int k, bi = (int) (bp - vary->bv), far = 0; float q = 0, m[3], c[3];
        if (of != vary->base || had != vary->bc) { int l, i, h; of = vary->base; had = vary->bc; free(box); box = malloc((had + 1) * sizeof *box);
            for (h = 0; h < had; h++) { const struct b_body *d = vary->bv[h].base; for (k = 0; k < 3; k++) { box[h][k] = 1e9f; box[h][3 + k] = -1e9f; } box[h][6] = 0;
                for (l = 0; l < d->lc; l++) { const struct b_lump *g = of->lv + d->l0 + l; for (i = 0; i < g->vc; i++) { const float *p = of->vv[of->iv[g->v0 + i]].p; float n = v_len(p); if (n > box[h][6]) box[h][6] = n;
                    for (k = 0; k < 3; k++) { if (p[k] < box[h][k]) box[h][k] = p[k]; if (p[k] > box[h][3 + k]) box[h][3 + k] = p[k]; } } } } }
        for (k = 0; k < 3; k++) { m[k] = up->r + (fabsf(up->v[k]) + fabsf(W[k])) * dt + 0.02f; c[k] = up->p[k] - O[k]; q += m[k]; }
        if (v_len(c) - q > box[bi][6]) return dt;
        if (E[0] == 1.0f || E[0] == -1.0f) for (k = 0; k < 3; k++) if (c[k] + m[k] < box[bi][k] || c[k] - m[k] > box[bi][3 + k]) far = 1;
        if (far) return dt;
    }
"""
    + s[j:]
)
# corners and edges that the ball cannot reach within the step are skipped as well
for name, test in (
    ("const struct b_vert *vp = base->vv + base->iv[lp->v0 + i];", "if (vp->p[0] < lo[0] || vp->p[0] > hi[0] || vp->p[1] < lo[1] || vp->p[1] > hi[1] || vp->p[2] < lo[2] || vp->p[2] > hi[2]) continue;"),
    ("const struct b_edge *ep = base->ev + base->iv[lp->e0 + i];", "{ const float *a = base->vv[ep->vi].p, *b = base->vv[ep->vj].p; if ((a[0] < lo[0] && b[0] < lo[0]) || (a[0] > hi[0] && b[0] > hi[0]) || (a[1] < lo[1] && b[1] < lo[1]) || (a[1] > hi[1] && b[1] > hi[1]) || (a[2] < lo[2] && b[2] < lo[2]) || (a[2] > hi[2] && b[2] > hi[2])) continue; }"),
):
    assert s.count(name) == 1, name
    s = s.replace(name, name + "\n            " + test)
a = "    /* Test all verts */"
assert s.count(a) == 1
s = s.replace(a, "    float lo[3], hi[3]; { int k; for (k = 0; k < 3; k++) { float m = up->r + (fabsf(up->v[k]) + fabsf(w[k])) * dt + 0.02f; lo[k] = up->p[k] - o[k] - m; hi[k] = up->p[k] - o[k] + m; } }\n" + a)

# all blocks of a part in one flat list (same order as the game's tree), boxes checked many at a time
i = s.index("static float sol_test_body(")
flat = """
struct flat { int n, c, *id; float *b[6], (*pack)[6]; };   /* pack: one box around every 16 blocks */
static void flat_add(struct flat *f, const struct s_base *base, int ni)
{
    const struct b_node *np = base->nv + ni; int i, k, v;
    for (i = 0; i < np->lc; i++) { const struct b_lump *q = base->lv + np->l0 + i; int j = f->n; if (q->fl & L_DETAIL) continue;
        for (k = 0; k < 3; k++) { f->b[k][j] = 1e9f; f->b[3 + k][j] = -1e9f; }
        for (v = 0; v < q->vc; v++) for (k = 0; k < 3; k++) { float c = base->vv[base->iv[q->v0 + v]].p[k]; if (c < f->b[k][j]) f->b[k][j] = c; if (c > f->b[3 + k][j]) f->b[3 + k][j] = c; }
        f->id[j] = np->l0 + i; f->n++; }
    if (np->ni >= 0) flat_add(f, base, np->ni);
    if (np->nj >= 0) flat_add(f, base, np->nj);
}
static float sol_test_flat(float dt, float T[3], const struct v_ball *up, const struct s_vary *vary, const struct v_body *bp, const float o[3], const float w[3])
{
    static const struct s_base *of; static struct flat *fl; static int had; const struct s_base *base = vary->base;
    float U[3], u, t = dt, lo[3], hi[3]; int i, k, n;
    if (of != base || had != vary->bc) { of = base; had = vary->bc; fl = calloc(had + 1, sizeof *fl);
        for (i = 0; i < had; i++) { fl[i].id = malloc((base->lc + 1) * sizeof (int)); for (k = 0; k < 6; k++) fl[i].b[k] = malloc((base->lc + 1) * sizeof (float)); flat_add(fl + i, base, vary->bv[i].base->ni);
            fl[i].id = realloc(fl[i].id, (fl[i].n + 1) * sizeof (int)); for (k = 0; k < 6; k++) fl[i].b[k] = realloc(fl[i].b[k], (fl[i].n + 1) * sizeof (float));
            fl[i].c = (fl[i].n + 15) / 16; fl[i].pack = malloc((fl[i].c + 1) * sizeof *fl[i].pack); for (n = 0; n < fl[i].c; n++) for (k = 0; k < 6; k++) { int j; fl[i].pack[n][k] = k < 3 ? 1e9f : -1e9f;
                for (j = 16 * n; j < fl[i].n && j < 16 * n + 16; j++) { float x = fl[i].b[k][j]; if (k < 3 ? x < fl[i].pack[n][k] : x > fl[i].pack[n][k]) fl[i].pack[n][k] = x; } } } }
    { const struct flat *f = fl + (bp - vary->bv); const float *restrict a = f->b[0], *restrict b = f->b[1], *restrict c = f->b[2], *restrict d = f->b[3], *restrict e = f->b[4], *restrict g = f->b[5];
    for (k = 0; k < 3; k++) { float m = up->r + (fabsf(up->v[k]) + fabsf(w[k])) * dt + 0.02f; lo[k] = up->p[k] - o[k] - m; hi[k] = up->p[k] - o[k] + m; }
    n = f->n;
    int c0, e0; for (c0 = 0; c0 < f->c; c0++) { const float *q = f->pack[c0]; if (hi[0] < q[0] || hi[1] < q[1] || hi[2] < q[2] || lo[0] > q[3] || lo[1] > q[4] || lo[2] > q[5]) continue;
        e0 = 16 * c0 + 16 < n ? 16 * c0 + 16 : n;
        for (i = 16 * c0; i < e0; i++) { if (!((hi[0] >= a[i]) & (hi[1] >= b[i]) & (hi[2] >= c[i]) & (lo[0] <= d[i]) & (lo[1] <= e[i]) & (lo[2] <= g[i]))) continue;
            if ((u = sol_test_lump(t, U, up, base, base->lv + f->id[i], o, w)) < t) { v_cpy(T, U); t = u; } } } }
    return t;
}

"""
s = s[:i] + flat + s[i:]
i = s.index("static float sol_test_body(")
rest = s[i:]
a = "    sol_body_p(O, vary, bp, 0.0f);\n"
assert rest.count(a) == 1
rest = rest.replace(a, "    if (bp->mi < 0 && bp->mj < 0) {   /* a part that never moves */\n        static const float z[3]; if ((u = sol_test_flat(dt, U, up, vary, bp, z, z)) < dt) { v_cpy(T, U); v_cpy(V, z); dt = u; }\n        return dt;\n    }\n" + a)
assert rest.count("sol_test_node(") == 2, rest.count("sol_test_node(")
rest = rest.replace("sol_test_node(dt, U, &ball, vary->base, np, z, z)", "sol_test_flat(dt, U, &ball, vary, bp, z, z)").replace("sol_test_node(dt, U, up, vary->base, np, O, W)", "sol_test_flat(dt, U, up, vary, bp, O, W)")
assert rest.count("sol_test_node(") == 0
s = s[:i] + rest
Path(sys.argv[2]).write_text("#include <stdlib.h>\n#include <math.h>\n" + s)
