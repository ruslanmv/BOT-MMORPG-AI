// SPDX-License-Identifier: GPL-2.0-only
// One offline FooBillard++ 3.43~svn170 pool stroke, with five balls in play.
#include <ctype.h>
#include <stdio.h>
#include <string.h>
#include "billard.h"
#include "sys_stuff.h"
#include "billard3d.h"

VMfloat options_table_size = 2.1336;
int options_jump_shots = 0;

enum { N = 5, SAMPLES = 750, STRIDE = 2, STEPS = STRIDE * SAMPLES };
static const int numbers[N] = {0, 1, 2, 4, 8};
// BM_add2path stores the path even without a display. Reserve its maximum.
static VMvect path[N][STEPS];

static int setup(char *line, BallType *balls) {
    double input[2*N + 2];
    for (int i = 0; i < 2*N + 2; ++i) {
        char *end;
        input[i] = strtod(line, &end);
        if (end == line || !isfinite(input[i]) || (*end && !isspace((unsigned char)*end)))
            return 0;
        line = end;
    }
    while (isspace((unsigned char)*line)) ++line;
    double angle = input[2*N], power = input[2*N + 1];
    if (*line || power < 0 || power > 1) return 0;
    for (int i = 0; i < N; ++i) {
        double x = input[2*i], y = input[2*i+1];
        if (fabs(x) > (TABLE_W - BALL_D)/2 || fabs(y) > (TABLE_L - BALL_D)/2)
            return 0;
        for (int j = 0; j < i; ++j) {
            if (hypot(x - balls[j].r.x, y - balls[j].r.y) < BALL_D) return 0;
        }
        balls[i].r = vec_xyz(x, y, 0);
    }
    // Same centered, horizontal contact as queue_shot with no spin.
    balls[0].v = vec_scale(vec_xyz(cos(angle), sin(angle), 0), power * CUEBALL_MAXSPEED);
    return 1;
}

static void write_positions(const VMvect *points) {
    for (int i = 0; i < N; ++i) printf(" %.9g %.9g", points[i].x, points[i].y);
}

static int shoot(char *line, BordersType *walls, const BallType *initial, int trace) {
    BallType balls[N];
    memcpy(balls, initial, sizeof balls);
    if (!setup(line, balls)) return 0;
    BallsType table = {.nr = N, .gametype = GAME_8BALL, .ball = balls};
    struct Player players[2] = {0};
    BM_reset_move_info();

    // The engine clears the hole and position when removing a ball.
    VMvect last[N], frames[SAMPLES][N];
    int hole[N] = {0};
    for (int i = 0; i < N; ++i) last[i] = balls[i].r;
    int count = 0, moving = 1;
    double distance[N] = {0};
    for (int step = 0; moving && step < STEPS; ++step) {
        if (trace && step % STRIDE == 0) memcpy(frames[count++], last, sizeof last);
        moving = proceed_dt(&table, walls, 0.01, players);
        for (int i = 0; i < N; ++i) {
            BallType *b = &balls[i];
            if (!b->in_game) continue;
            if (!isfinite(b->r.x) || !isfinite(b->r.y) || !isfinite(b->r.z)) return 0;
            if (b->in_hole) hole[i] = b->in_hole;
            if (step >= STEPS - 100) distance[i] += vec_abs(vec_diff(last[i], b->r));
            last[i] = b->r;
        }
    }
    // Residual spin can alternate tiny opposite velocities indefinitely.
    // After 15 seconds accept only sub-mm total travel in the last second
    // and speed below the engine's 10 mm/s slide threshold.
    for (int i = 0; i < N; ++i) {
        if (!balls[i].in_game) continue;
        if (balls[i].in_hole || (moving && (distance[i] >= 0.001 ||
                                           !(vec_abs(balls[i].v) < 0.01))))
            return 0;
    }

    printf("%d", BM_get_1st_ball_hit());
    for (int i = 0; i < N; ++i) printf(" %d", balls[i].in_game ? -1 : (hole[i] ? hole[i]-1 : -2));
    write_positions(last);
    for (int i = 0; i < count; ++i) write_positions(frames[i]);
    putchar('\n');
    return 1;
}

int main(int argc, char **argv) {
    int trace = argc == 2 && !strcmp(argv[1], "--trace");
    if (argc != 1 && !trace) return 2;
    BordersType walls = {0};
    BallsType rack = {0};
    create_6hole_walls(&walls);
    create_8ball_scene(&rack);
    BallType initial[N];
    for (int i = 0; i < N; ++i) {
        // Upstream 8-ball racks randomize the number at each array index.
        initial[i] = *BM_get_ball_by_nr(numbers[i], &rack);
        initial[i].path = path[i];
        initial[i].pathsize = STEPS;
    }
    free(rack.ball);
    int status = 0;
    char line[1024];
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
