// SPDX-License-Identifier: GPL-2.0-only
// Local command-line harness for FooBillard++ 3.43~svn170, final 9-ball shot.
#include <stdio.h>
#include <string.h>
#include "billard.h"
#include "sys_stuff.h"
#include "billard3d.h"

VMfloat options_table_size = 2.1336;
int options_jump_shots = 0;

enum { MAX_SAMPLES = 750, STRIDE = 2, STEPS = MAX_SAMPLES * STRIDE };
// FooBillard++ records the entire path in BM_add2path even when rendering is off.
static VMvect path[2][STEPS];

static int on_table(double x, double y) {
    return fabs(x) <= (TABLE_W - BALL_D) / 2 && fabs(y) <= (TABLE_L - BALL_D) / 2;
}

static int shoot(const char *line, BordersType *walls, const BallType initial[2], int trace) {
    double x, y, tx, ty, angle, power;
    char extra;
    if (sscanf(line, "%lf %lf %lf %lf %lf %lf %c",
               &x, &y, &tx, &ty, &angle, &power, &extra) != 6 ||
        !on_table(x, y) || !on_table(tx, ty) || hypot(x - tx, y - ty) < BALL_D ||
        !isfinite(angle) || !(0 <= power && power <= 1)) {
        return 0;
    }

    BallType pair[] = {initial[0], initial[1]};
    BallsType balls = {.nr = 2, .gametype = GAME_9BALL, .ball = pair};
    struct Player players[2] = {0};
    pair[0].r = vec_xyz(x, y, 0);
    pair[1].r = vec_xyz(tx, ty, 0);
    // Flat cue through the center, equivalent to queue_shot with no offset.
    pair[0].v = vec_scale(vec_xyz(cos(angle), sin(angle), 0), power * CUEBALL_MAXSPEED);
    BM_reset_move_info();

    VMvect last[] = {pair[0].r, pair[1].r};
    double frames[MAX_SAMPLES][4];
    int pocket = -1, moving = 1, count = 0;
    for (int step = 0; moving && step < STEPS; ++step) {
        if (trace && step % STRIDE == 0) {
            for (int i = 0; i < 2; ++i) {
                frames[count][2*i] = last[i].x;
                frames[count][2*i+1] = last[i].y;
            }
            ++count;
        }
        moving = proceed_dt(&balls, walls, 0.01, players);
        if (pair[1].in_hole) pocket = pair[1].in_hole - 1;
        for (int i = 0; i < 2; ++i) {
            if (pair[i].in_game) last[i] = pair[i].r;
            if (!isfinite(last[i].x) || !isfinite(last[i].y)) return 0;
        }
    }
    // With near-zero residual spin the upstream integrator can alternate
    // sub-mm/s velocities indefinitely. Reject genuinely unfinished shots.
    if (moving) {
        for (int i = 0; i < 2; ++i) {
            if (pair[i].in_game && (pair[i].in_hole || !(vec_abs(pair[i].v) < 0.001)))
                return 0;
        }
    }

    // The engine clears a removed ball's coordinates and hole number. Distinguish
    // a real pocket from a ball leaving the table by tracking entry above.
    int potted = !pair[1].in_game && pocket >= 0;
    printf("%d %d %d %.9g %.9g %.9g %.9g %d", potted, BM_get_white_out(),
           BM_get_1st_ball_hit() == 9, last[0].x, last[0].y, last[1].x, last[1].y,
           potted ? pocket : -1);
    for (int i = 0; i < count; ++i) {
        for (int j = 0; j < 4; ++j) printf(" %.9g", frames[i][j]);
    }
    putchar('\n');
    return 1;
}

int main(int argc, char **argv) {
    int trace = argc == 2 && !strcmp(argv[1], "--trace");
    if (argc != 1 && !trace) return 2;
    BordersType walls = {0};
    BallsType rack = {0};
    create_6hole_walls(&walls);
    create_9ball_scene(&rack);
    BallType initial[] = {*BM_get_ball_by_nr(0, &rack), *BM_get_ball_by_nr(9, &rack)};
    for (int i = 0; i < 2; ++i) {
        initial[i].path = path[i];
        initial[i].pathsize = STEPS;
    }
    free(rack.ball);
    int status = 0;
    char line[512];
    while (fgets(line, sizeof line, stdin)) {
        if ((!strchr(line, '\n') && !feof(stdin)) || !shoot(line, &walls, initial, trace)) {
            fprintf(stderr, "Invalid or unsettled FooBillard++ shot\n");
            status = 1;
            break;
        }
        fflush(stdout);
    }
    free(walls.border);
    free(walls.hole);
    return status || ferror(stdin) || ferror(stdout);
}
