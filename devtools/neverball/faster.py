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
Path(sys.argv[2]).write_text("#include <stdlib.h>\n#include <math.h>\n" + s)
