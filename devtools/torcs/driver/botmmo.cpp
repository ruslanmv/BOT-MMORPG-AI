// BOT-MMORPG-AI driver for TORCS (docs/torcs-task.md), GPL-2.0-or-later like the game's own robots.
// A small neural network (weights in the text file $BOTMMO_NET) chooses the racing line and the speed; fixed code turns
// the wheel and pedals. With $BOTMMO_OUT set (practice) it writes one JSON line after $BOTMMO_LAPS laps and stops.
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <vector>
#include <tgf.h>
#include <track.h>
#include <car.h>
#include <raceman.h>
#include <robottools.h>
#include <robot.h>

static const int NWIN = 13, NHILL = 4, NBANK = 3, NOLD = NWIN + 5, NLINE = 6, NIN = NOLD + 1 + NHILL + NBANK + 1 + NLINE;
static const int NHID = 16, NOUT = 3, NGLOB = 12;
static const int NPAR = NGLOB + (NIN + 1) * NHID + (NHID + 1) * NOUT;
// windows of the road shape, in metres from the car (two behind it)
static const float WIN[NWIN][2] = {{-60, -20}, {-20, 0}, {0, 10}, {10, 20}, {20, 35}, {35, 50}, {50, 70},
                                   {70, 95}, {95, 125}, {125, 160}, {160, 200}, {200, 260}, {260, 340}};
static const float HILL[NHILL][2] = {{0, 30}, {30, 80}, {80, 150}, {150, 250}}, BANK[NBANK][2] = {{-5, 15}, {15, 50}, {50, 110}};
static const float LINE[NLINE][2] = {{0, 15}, {15, 35}, {35, 65}, {65, 105}, {105, 160}, {160, 240}};  // racing line's bends
static bool calmBack = false;  // coming back after a spin
static float P[NPAR];
static std::vector<float> curv, half;  // per metre: curvature (left +), half width
static std::vector<float> bank_, slope_, bend, grip_;  // per metre: left side higher +, uphill +, valley + / crest -, road grip
static std::vector<float> line_, lcurv;  // the racing line: metres left of the middle, and its curvature
static std::vector<double> csum, zsum, bsum, lsum;
static int N = 0;
static tTrack *track_;
static float offs = 0, stuck = 0, sumOff = 0, clutchT = 0;
static std::vector<float> care_;  // memory: 1 = normal, less where the car lost the road before in this race
static float calm = 0;
static double maxDist = 0, lastProgress = 0;
static int laps = 3;
static float vmaxSeen = 0;
static FILE *trace = NULL;

static int wrap(int i) { i %= N; return i < 0 ? i + N : i; }
static float mean(const std::vector<double> &sum, float s, const float *w) {
  int a = (int)floorf(s + w[0]), b = (int)floorf(s + w[1]);
  if (b <= a) b = a + 1;
  double x = 0;
  int i = wrap(a), j = i + (b - a);
  x = (j <= N) ? sum[j] - sum[i] : sum[N] - sum[i] + sum[j - N];
  return (float)(x / (b - a));
}

static float meanCurv(float s, const float *w) { return mean(csum, s, w); }
static void total(const std::vector<float> &v, std::vector<double> &sum) {
  sum.assign(N + 1, 0);
  for (int i = 0; i < N; i++) sum[i + 1] = sum[i] + v[i];
}

// The racing line, worked out from the track map before the start: a path inside the road whose bends change as evenly as
// possible (the idea of R. Coulom's K1999), found with coarse steps first and then finer ones.
static const float STEP = 3;
static void racingLine(const std::vector<float> &X, const std::vector<float> &Y, const std::vector<float> &NX, const std::vector<float> &NY, float halfCar) {
  int n = N / (int)STEP;
  std::vector<double> o(n, 0), x(n), y(n), nx(n), ny(n), lim(n);
  for (int i = 0; i < n; i++) {
    int m = (int)((double)i * N / n);
    x[i] = X[m]; y[i] = Y[m]; nx[i] = NX[m]; ny[i] = NY[m];
    lim[i] = fmaxf(0.2f, half[m] - halfCar - 0.5f);
  }
  #define PX(i) (x[i] + nx[i] * o[i])
  #define PY(i) (y[i] + ny[i] * o[i])
  auto bendOf = [&](int a, int b, int c) {  // curvature of the circle through three points, left +
    double ux = PX(b) - PX(a), uy = PY(b) - PY(a), vx = PX(c) - PX(b), vy = PY(c) - PY(b), wx = PX(c) - PX(a), wy = PY(c) - PY(a);
    double d = sqrt((ux * ux + uy * uy) * (vx * vx + vy * vy) * (wx * wx + wy * wy));
    return d < 1e-9 ? 0.0 : 2 * (ux * vy - uy * vx) / d;
  };
  for (int st = 64; st >= 1; st /= 2) {
    if (st * 8 > n) continue;
    int cnt = n / st;
    auto at = [&](int j) { return ((j % cnt + cnt) % cnt) * st; };
    for (int it = 0; it < 120 * (int)sqrt((double)st) + 120; it++)
      for (int j = 0; j < cnt; j++) {
        int a = at(j - 2), b = at(j - 1), i = at(j), c = at(j + 1), d = at(j + 2);
        double k0 = bendOf(a, b, i), k1 = bendOf(i, c, d), old = o[i];
        double l0 = hypot(PX(i) - PX(b), PY(i) - PY(b)), l1 = hypot(PX(c) - PX(i), PY(c) - PY(i));
        double want = (k0 * l1 + k1 * l0) / (l0 + l1 + 1e-9), cur = bendOf(b, i, c);
        o[i] = old + 0.1; double slope = (bendOf(b, i, c) - cur) / 0.1;
        double nw = fabs(slope) > 1e-9 ? old + (want - cur) / slope : old;
        nw = old + fmax(-1.0, fmin(1.0, nw - old));
        o[i] = fmax(-lim[i], fmin(lim[i], nw));
      }
    if (st > 1)  // fill the points between
      for (int j = 0; j < cnt; j++) {
        int a = at(j), b = at(j + 1), len = j == cnt - 1 ? n - a : st;
        for (int q = 1; q < len; q++) { double v = o[a] + (o[b] - o[a]) * q / len; o[a + q] = fmax(-lim[a + q], fmin(lim[a + q], v)); }
      }
  }
  line_.assign(N, 0); lcurv.assign(N, 0);
  std::vector<double> k(n);
  for (int i = 0; i < n; i++) k[i] = bendOf((i + n - 2) % n, i, (i + 2) % n);
  for (int m = 0; m < N; m++) {
    double f = (double)m * n / N; int i = (int)f % n, q = (i + 1) % n; f -= (int)f;
    line_[m] = o[i] * (1 - f) + o[q] * f; lcurv[m] = k[i] * (1 - f) + k[q] * f;
  }
  total(lcurv, lsum);
}

static void loadNet() {
  memset(P, 0, sizeof(P));
  const char *f = getenv("BOTMMO_NET");
  FILE *fp = f ? fopen(f, "r") : NULL;
  if (!fp) return;
  for (int i = 0; i < NPAR; i++) if (fscanf(fp, "%f", &P[i]) != 1) { fprintf(stderr, "botmmo: bad weights\n"); _exit(3); }
  fclose(fp);
}

static void initTrack(int, tTrack *track, void *, void **parm, tSituation *) {
  track_ = track;
  loadNet();
  const char *l = getenv("BOTMMO_LAPS");
  if (l) laps = atoi(l);
  // the car setup the game ships for this car (its own driver "bt" uses the same)
  *parm = GfParmReadFile("drivers/bt/2/default.xml", GFPARM_RMODE_STD);
  N = (int)track->length;
  curv.assign(N, 0); half.assign(N, 5);
  bank_.assign(N, 0); slope_.assign(N, 0); bend.assign(N, 0); grip_.assign(N, 1.2f);
  std::vector<float> z(N, 0), X(N), Y(N), NX(N), NY(N);
  tTrackSeg *s = track->seg;
  for (int i = 0; i < track->nseg; i++, s = s->next) {
    float k = s->type == TR_STR ? 0.0f : (s->type == TR_LFT ? 1.0f : -1.0f) / s->radius;
    for (int m = (int)s->lgfromstart; m < (int)(s->lgfromstart + s->length) + 1 && m < N; m++) {
      curv[m] = k; half[m] = s->width / 2; grip_[m] = s->surface->kFriction;
      float in = fmaxf(0, fminf(m - s->lgfromstart, s->length));
      tTrkLocPos p; p.seg = s; p.type = TR_LPOS_MAIN; p.toStart = s->type == TR_STR ? in : in / s->radius;
      p.toRight = s->width; p.toLeft = 0; p.toMiddle = s->width / 2; float hl = RtTrackHeightL(&p);
      p.toRight = 0; p.toLeft = s->width; p.toMiddle = -s->width / 2; float hr = RtTrackHeightL(&p);
      float x0, y0;  // the middle of the road here and the direction to its left side
      p.toRight = p.toLeft = s->width / 2; p.toMiddle = 0; RtTrackLocal2Global(&p, &X[m], &Y[m], TR_TOMIDDLE);
      p.toMiddle = 1; RtTrackLocal2Global(&p, &x0, &y0, TR_TOMIDDLE); NX[m] = x0 - X[m]; NY[m] = y0 - Y[m];
      bank_[m] = (hl - hr) / s->width; z[m] = (hl + hr) / 2;
    }
  }
  for (int i = 0; i < N; i++) {  // over 24 m, about what the car's springs even out
    slope_[i] = (z[wrap(i + 12)] - z[wrap(i - 12)]) / 24;
    bend[i] = (z[wrap(i + 12)] - 2 * z[i] + z[wrap(i - 12)]) / 144;
  }
  racingLine(X, Y, NX, NY, 0.97f);
  total(curv, csum); total(bend, zsum); total(bank_, bsum);
  if (*parm) {
    float fuel = 0.0008f * track->length * (laps + 1);
    GfParmSetNum(*parm, SECT_CAR, PRM_FUEL, (char *)NULL, fuel < 100 ? fuel : 100);
  }
}

static void newRace(int, tCarElt *, tSituation *) {
  care_.assign(N, 1.0f); calm = 0; calmBack = false;
  offs = stuck = sumOff = clutchT = 0; maxDist = lastProgress = 0; vmaxSeen = 0;
  const char *t = getenv("BOTMMO_TRACE");
  if (t) trace = fopen(t, "w");
}

static float gear(tCarElt *car) {
  if (car->_gear <= 0) return 1;
  float wr = car->_wheelRadius(2), up = car->_enginerpmRedLine / car->_gearRatio[car->_gear + car->_gearOffset];
  if (up * wr * 0.95f < car->_speed_x) return car->_gear + 1;
  if (car->_gear > 1) {
    float dn = car->_enginerpmRedLine / car->_gearRatio[car->_gear + car->_gearOffset - 1];
    if (dn * wr * 0.95f > car->_speed_x + 4.0f) return car->_gear - 1;
  }
  return car->_gear;
}

static void finish(tCarElt *car, double t, const char *why) {
  const char *o = getenv("BOTMMO_OUT");
  if (!o) return;
  FILE *f = fopen(o, "a");
  fprintf(f, "{\"why\":\"%s\",\"laps\":%d,\"dist\":%.1f,\"length\":%d,\"time\":%.3f,\"damage\":%d,\"off\":%.2f,\"best\":%.3f,\"top_kmh\":%.0f}\n",
          why, car->_laps - 1, car->_distRaced, N, t, car->_dammage, sumOff, car->_bestLapTime, vmaxSeen * 3.6);
  fclose(f);
  if (trace) fclose(trace);
  _exit(0);
}

static void drive(int, tCarElt *car, tSituation *sit) {
  memset(&car->ctrl, 0, sizeof(tCarCtrl));
  const float dt = RCM_MAX_DT_ROBOTS, G = 9.81f;
  float v = car->_speed_x, s = RtGetDistFromStart(car);
  if (!isfinite(v) || !isfinite(s) || !isfinite(car->_distRaced)) {  // the game's physics broke in a crash
    car->_distRaced = maxDist; finish(car, sit->currentTime, "crashed");
    return;
  }
  float hw = half[wrap((int)s)], mid = car->_trkPos.toMiddle;
  float yaw = RtTrackSideTgAngleL(&car->_trkPos) - car->_yaw;
  NORM_PI_PI(yaw);
  if (v > vmaxSeen) vmaxSeen = v;

  // what the network sees
  float in[NIN], h[NHID], out[NOUT];
  for (int i = 0; i < NWIN; i++) in[i] = tanhf(60.0f * meanCurv(s, WIN[i]));
  in[NWIN] = v / 40.0f - 1.0f; in[NWIN + 1] = mid / hw; in[NWIN + 2] = 3.0f * yaw;
  in[NWIN + 3] = car->_speed_y / 5.0f; in[NWIN + 4] = hw / 5.0f - 1.0f;
  in[NOLD] = (grip_[wrap((int)s)] - 1.15f) * 4;
  for (int i = 0; i < NHILL; i++) in[NOLD + 1 + i] = tanhf(200.0f * mean(zsum, s, HILL[i]));
  for (int i = 0; i < NBANK; i++) in[NOLD + 1 + NHILL + i] = tanhf(6.0f * mean(bsum, s, BANK[i]));
  float ideal = line_[wrap((int)s)];
  const int L0 = NOLD + 1 + NHILL + NBANK;
  in[L0] = (mid - ideal) / 2.0f;
  for (int i = 0; i < NLINE; i++) in[L0 + 1 + i] = tanhf(60.0f * mean(lsum, s, LINE[i]));
  const float *w = P + NGLOB;
  for (int j = 0; j < NHID; j++) { float a = *w++; for (int i = 0; i < NIN; i++) a += *w++ * in[i]; h[j] = tanhf(a); }
  for (int k = 0; k < NOUT; k++) { float a = *w++; for (int j = 0; j < NHID; j++) a += *w++ * h[j]; out[k] = a; }

  // out[0]: how far to leave the racing line (-1 right .. 1 left), out[1]: how much grip to use, out[2]: how late to brake
  float room = hw - car->_dimension_y / 2 - 0.3f; if (room < 0.5f) room = 0.5f;
  float want = 0.6f * tanhf(out[0]) * room, rate = 6.0f * expf(P[4]) * dt;
  offs += fmaxf(-rate, fminf(rate, want - offs));
  float mu0 = 0.83f * expf(P[0] + 0.7f * tanhf(out[1])), aero = 0.0006f * expf(P[1]);
  float brk0 = 5.8f * expf(P[2] + 0.7f * tanhf(out[2]));

  // remember where the car slid away or left the road: next lap it takes that corner slower
  bool lost = sit->currentTime > 5 && (fabsf(yaw) > 0.6f || fabsf(mid) > hw || (v > 8 && fabsf(car->_speed_y) > 0.35f * v));
  if (lost && calm <= 0) for (int d = -80; d < 25; d++) { float &c = care_[wrap((int)s + d)]; c = fmaxf(0.4f, c * 0.75f); }
  calm = lost ? 3.0f : calm - dt;

  // the speed the coming corners allow: from far to near, with braking weaker while the tyres are busy turning
  float next = 1e4f, far = 400;
  for (int d = 396; d >= 0; d -= (d <= 60 ? 3 : 6)) {
    int i = wrap((int)s + d);
    const float W2[2] = {-3, 4};
    float kc = mean(lsum, (float)i, W2), k = fabsf(kc), mu = mu0 * grip_[i] * care_[i], b = bend[i] * expf(P[8]);
    float help = kc > 0 ? -bank_[i] : bank_[i];          // a corner banked to the inside helps
    float a = 1e4f, top = mu * G + G * help * expf(P[9]);  // v^2 k = (mu + bank) g + mu (aero g + hill) v^2
    float den = k - mu * (aero * G + b);
    if (k > 5e-4f && den > 1e-4f) a = fmaxf(25, top / den);
    // do not fly over a crest: the learned caution counts in corners only, a straight crest needs none of it
    float over = bend[i] * expf(P[8] * fminf(1, k / 0.004f));
    if (over < -1e-3f) a = fminf(a, 0.9f * G / -over);
    float used = fminf(1, next / a), brk = fmaxf(1.5f, brk0 * grip_[i] + G * slope_[i]);  // braking is weaker downhill
    next = fminf(a, next + 2 * (far - d) * brk * sqrtf(fmaxf(0.02f, 1 - used * used)));
    far = d;
  }
  float vt = sqrtf(next);

  // off the road or turned the wrong way: come back calmly (middle of the road, half the wheel, little gas) until the car
  // is straight on the road again; hurrying makes it swing from side to side
  bool back = fabsf(mid) > hw + 0.3f || fabsf(yaw) > 0.6f;
  if (back && v < 12.0f) calmBack = true;
  else if (fabsf(mid) < hw - 0.5f && fabsf(yaw) < 0.25f && fabsf(car->_speed_y) < 2 && v > 3) calmBack = false;

  // steer to a point on the wanted line
  float L = 6.0f * expf(P[5]) + 0.33f * expf(P[6]) * fmaxf(v, 0);
  if (calmBack) L = 12;
  tTrackSeg *seg = car->_trkPos.seg;
  float left = L + ((seg->type == TR_STR) ? car->_trkPos.toStart : car->_trkPos.toStart * seg->radius);
  while (left > seg->length) { left -= seg->length; seg = seg->next; }
  tTrkLocPos lp; lp.seg = seg; lp.type = TR_LPOS_MAIN; lp.toStart = seg->type == TR_STR ? left : left / seg->radius;
  float go = fmaxf(-room, fminf(room, line_[wrap((int)(s + L))] + offs));
  if (calmBack) go = 0;
  lp.toMiddle = go; lp.toRight = seg->width / 2 + go; lp.toLeft = seg->width / 2 - go;
  float X, Y;
  RtTrackLocal2Global(&lp, &X, &Y, TR_TOMIDDLE);
  float ang = atan2f(Y - car->_pos_Y, X - car->_pos_X) - car->_yaw;
  NORM_PI_PI(ang);
  float slide = v > 5 ? atan2f(car->_speed_y, v) : 0;
  float turn = v * mean(lsum, s, LINE[0]) - car->_yaw_rate;  // how much the car should turn more than it does
  car->_steerCmd = fmaxf(-1, fminf(1, (ang * (1.0f + P[7]) + 0.3f * expf(P[10]) * slide + (0.05f + 0.1f * P[11]) * (v > 10 ? turn : 0)) / car->_steerLock));

  // sliding wide: the wheel is turned far and the car is still away from the line, so go slower
  float wide = fabsf(mid - ideal - offs) - 1.5f, turned = fabsf(car->_steerCmd) - 0.4f;
  if (v > 15 && wide > 0 && turned > 0) vt = fminf(vt, v * (1 - fminf(0.25f, 0.15f * wide * turned)));

  if (back) vt = fminf(vt, fmaxf(12, v));
  if (calmBack) {
    vt = fminf(vt, fmaxf(12.0f, 0.9f * v));
    if (v < 20) car->_steerCmd = fmaxf(-0.8f, fminf(0.8f, (ang + slide) / car->_steerLock));
  }

  // pedals, with simple grip helpers (as the game's own drivers have)
  float e = vt - v, acc = e > 0 ? fminf(1, e / 1.5f) : 0, br = e < -0.5f ? fminf(1, -e / (4.0f * expf(P[3]))) : 0;
  float rear = (car->_wheelSpinVel(REAR_RGT) + car->_wheelSpinVel(REAR_LFT)) * car->_wheelRadius(REAR_LFT) / 2, all = 0;
  for (int i = 0; i < 4; i++) all += car->_wheelSpinVel(i) * car->_wheelRadius(i) / 4;
  if (back && !calmBack) { acc = fminf(acc, 0.5f); br = fminf(br, 0.5f); }
  if (calmBack) {
    acc = fminf(acc, 0.4f + 0.5f * fmaxf(fmaxf(0, 1 - 2 * fabsf(car->_steerCmd)), fminf(1, stuck / 1.5f))); br = fminf(br, 0.5f);
    if (rear - v > 1.0f) acc -= fminf(acc, (rear - v - 1.0f) / 4.0f);
  }
  if (rear - v > 2.0f) acc -= fminf(acc, (rear - v - 2.0f) / 10.0f);
  if (v > 3 && v - all > 2.0f) br -= fminf(br, (v - all - 2.0f) / 5.0f);
  car->_gearCmd = (int)gear(car);

  // stuck: drive backwards for a moment
  if (fabsf(car->_speed_x) < 2.0f && sit->currentTime > 5) stuck += dt; else if (stuck < 2.0f) stuck = 0;
  if (stuck >= 2.0f) {
    stuck += dt; car->_gearCmd = -1; acc = 0.6f; br = 0; car->_steerCmd = -car->_steerCmd;
    if (stuck > 5.0f) stuck = 0;
  }
  else if (v < -2) { acc = 0; br = 1; car->_gearCmd = 1; }  // rolling backwards after a spin: stop first
  car->_accelCmd = acc; car->_brakeCmd = br;
  if (car->_gear <= 1) {  // let the clutch come slowly at the start
    clutchT = fminf(1.5f, clutchT + dt); car->_clutchCmd = car->_gear == 1 ? fmaxf(0, 0.5f * (1 - clutchT / 1.0f)) : 0;
  }

  if (fabsf(mid) > hw) sumOff += dt;
  if (car->_distRaced > maxDist + 1) { maxDist = car->_distRaced; lastProgress = sit->currentTime; }
  if (trace && ((int)(sit->currentTime / dt)) % 5 == 0)
    fprintf(trace, "{\"t\":%.2f,\"s\":%.1f,\"lap\":%d,\"kmh\":%.0f,\"want_kmh\":%.0f,\"mid\":%.2f,\"line\":%.2f,\"half\":%.1f,\"steer\":%.3f,\"gas\":%.2f,\"brake\":%.2f,\"gear\":%d,\"x\":%.1f,\"y\":%.1f,\"damage\":%d}\n",
            sit->currentTime, s, car->_laps, v * 3.6, fminf(vt * 3.6f, 360), mid, ideal + offs, hw, car->_steerCmd, acc, br, car->_gear, car->_pos_X, car->_pos_Y, car->_dammage);
  if (getenv("BOTMMO_OUT")) {
    if (car->_laps > laps) finish(car, sit->currentTime, "finished");
    if (sit->currentTime - lastProgress > 12) finish(car, sit->currentTime, "stuck");
    if (car->_dammage > 9000) finish(car, sit->currentTime, "crashed");
    if (sit->currentTime > 60 + laps * N / 12.0) finish(car, sit->currentTime, "too slow");
  }
}

static int pitcmd(int, tCarElt *, tSituation *) { return ROB_PIT_IM; }
static void endRace(int, tCarElt *, tSituation *) {}
static void shutdown_(int) { if (trace) { fclose(trace); trace = NULL; } }
static int initFuncPt(int index, void *pt) {
  tRobotItf *itf = (tRobotItf *)pt;
  itf->rbNewTrack = initTrack; itf->rbNewRace = newRace; itf->rbDrive = drive; itf->rbPitCmd = pitcmd;
  itf->rbEndRace = endRace; itf->rbShutdown = shutdown_; itf->index = index;
  return 0;
}
extern "C" int botmmo(tModInfo *m) {
  memset(m, 0, 10 * sizeof(tModInfo));
  m[0].name = strdup("botmmo"); m[0].desc = strdup("BOT-MMORPG-AI"); m[0].fctInit = initFuncPt; m[0].gfId = ROB_IDENT; m[0].index = 0;
  return 0;
}
