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

static const int NWIN = 13, NIN = NWIN + 5, NHID = 16, NOUT = 3, NGLOB = 8;
static const int NPAR = NGLOB + (NIN + 1) * NHID + (NHID + 1) * NOUT;
// windows of the road shape, in metres from the car (two behind it)
static const float WIN[NWIN][2] = {{-60, -20}, {-20, 0}, {0, 10}, {10, 20}, {20, 35}, {35, 50}, {50, 70},
                                   {70, 95}, {95, 125}, {125, 160}, {160, 200}, {200, 260}, {260, 340}};
static float P[NPAR];
static std::vector<float> curv, half;  // per metre: curvature (left +), half width
static std::vector<double> csum;
static int N = 0;
static tTrack *track_;
static float offs = 0, stuck = 0, sumOff = 0, clutchT = 0;
static double maxDist = 0, lastProgress = 0;
static int laps = 3;
static float vmaxSeen = 0;
static FILE *trace = NULL;

static int wrap(int i) { i %= N; return i < 0 ? i + N : i; }
static float meanCurv(float s, const float *w) {
  int a = (int)floorf(s + w[0]), b = (int)floorf(s + w[1]);
  if (b <= a) b = a + 1;
  double x = 0;
  int i = wrap(a), j = i + (b - a);
  x = (j <= N) ? csum[j] - csum[i] : csum[N] - csum[i] + csum[j - N];
  return (float)(x / (b - a));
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
  tTrackSeg *s = track->seg;
  for (int i = 0; i < track->nseg; i++, s = s->next) {
    float k = s->type == TR_STR ? 0.0f : (s->type == TR_LFT ? 1.0f : -1.0f) / s->radius;
    for (int m = (int)s->lgfromstart; m < (int)(s->lgfromstart + s->length) + 1 && m < N; m++) {
      curv[m] = k; half[m] = s->width / 2;
    }
  }
  csum.assign(N + 1, 0);
  for (int i = 0; i < N; i++) csum[i + 1] = csum[i] + curv[i];
  if (*parm) {
    float fuel = 0.0008f * track->length * (laps + 1);
    GfParmSetNum(*parm, SECT_CAR, PRM_FUEL, (char *)NULL, fuel < 100 ? fuel : 100);
  }
}

static void newRace(int, tCarElt *, tSituation *) {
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
  const float *w = P + NGLOB;
  for (int j = 0; j < NHID; j++) { float a = *w++; for (int i = 0; i < NIN; i++) a += *w++ * in[i]; h[j] = tanhf(a); }
  for (int k = 0; k < NOUT; k++) { float a = *w++; for (int j = 0; j < NHID; j++) a += *w++ * h[j]; out[k] = a; }

  // out[0]: where to drive (-1 right edge .. 1 left edge), out[1]: how much grip to use, out[2]: how late to brake
  float room = hw - car->_dimension_y / 2 - 0.3f; if (room < 0.5f) room = 0.5f;
  float want = tanhf(out[0]) * room, rate = 6.0f * expf(P[4]) * dt;
  offs += fmaxf(-rate, fminf(rate, want - offs));
  float mu = 1.0f * expf(P[0] + 0.7f * tanhf(out[1])), aero = 0.0006f * expf(P[1]);
  float brk = 7.0f * expf(P[2] + 0.7f * tanhf(out[2]));

  // the speed the coming corners allow
  float vt = 100.0f;
  for (int d = 0; d < 340; d += (d < 60 ? 3 : 6)) {
    int i = wrap((int)s + d);
    const float W2[2] = {-6, 6};
    float k = fabsf(meanCurv((float)i, W2));
    if (k < 5e-4f) continue;
    float den = k - aero * mu * G, a = den <= 1e-4f ? 1e4f : mu * G / den;   // v^2 k = mu g (1 + aero v^2)
    float lim = sqrtf(a + 2.0f * brk * d);
    if (lim < vt) vt = lim;
  }

  // steer to a point on the wanted line
  float L = 6.0f * expf(P[5]) + 0.33f * expf(P[6]) * fmaxf(v, 0);
  tTrackSeg *seg = car->_trkPos.seg;
  float left = L + ((seg->type == TR_STR) ? car->_trkPos.toStart : car->_trkPos.toStart * seg->radius);
  while (left > seg->length) { left -= seg->length; seg = seg->next; }
  tTrkLocPos lp; lp.seg = seg; lp.type = TR_LPOS_MAIN; lp.toStart = seg->type == TR_STR ? left : left / seg->radius;
  lp.toMiddle = offs; lp.toRight = seg->width / 2 + offs; lp.toLeft = seg->width / 2 - offs;
  float X, Y;
  RtTrackLocal2Global(&lp, &X, &Y, TR_TOMIDDLE);
  float ang = atan2f(Y - car->_pos_Y, X - car->_pos_X) - car->_yaw;
  NORM_PI_PI(ang);
  float slide = v > 5 ? atan2f(car->_speed_y, v) : 0;
  car->_steerCmd = fmaxf(-1, fminf(1, (ang * (1.0f + P[7]) + 0.3f * slide) / car->_steerLock));

  // sliding wide: the wheel is turned far and the car is still away from the line, so go slower
  float wide = fabsf(mid - offs) - 1.5f, turned = fabsf(car->_steerCmd) - 0.4f;
  if (v > 15 && wide > 0 && turned > 0) vt = fminf(vt, v * (1 - fminf(0.25f, 0.15f * wide * turned)));

  // pedals, with simple grip helpers (as the game's own drivers have)
  float e = vt - v, acc = e > 0 ? fminf(1, e / 1.5f) : 0, br = e < -0.5f ? fminf(1, -e / (4.0f * expf(P[3]))) : 0;
  float rear = (car->_wheelSpinVel(REAR_RGT) + car->_wheelSpinVel(REAR_LFT)) * car->_wheelRadius(REAR_LFT) / 2, all = 0;
  for (int i = 0; i < 4; i++) all += car->_wheelSpinVel(i) * car->_wheelRadius(i) / 4;
  if (rear - v > 2.0f) acc -= fminf(acc, (rear - v - 2.0f) / 10.0f);
  if (v > 3 && v - all > 2.0f) br -= fminf(br, (v - all - 2.0f) / 5.0f);
  car->_gearCmd = (int)gear(car);

  // stuck: drive backwards for a moment
  if (fabsf(car->_speed_x) < 2.0f && sit->currentTime > 5) stuck += dt; else if (stuck < 2.0f) stuck = 0;
  if (stuck >= 2.0f) {
    stuck += dt; car->_gearCmd = -1; acc = 0.6f; br = 0; car->_steerCmd = -car->_steerCmd;
    if (stuck > 5.0f) stuck = 0;
  }
  car->_accelCmd = acc; car->_brakeCmd = br;
  if (car->_gear <= 1) {  // let the clutch come slowly at the start
    clutchT = fminf(1.5f, clutchT + dt); car->_clutchCmd = car->_gear == 1 ? fmaxf(0, 0.5f * (1 - clutchT / 1.0f)) : 0;
  }

  if (fabsf(mid) > hw) sumOff += dt;
  if (car->_distRaced > maxDist + 1) { maxDist = car->_distRaced; lastProgress = sit->currentTime; }
  if (trace && ((int)(sit->currentTime / dt)) % 5 == 0)
    fprintf(trace, "{\"t\":%.2f,\"s\":%.1f,\"lap\":%d,\"kmh\":%.0f,\"want_kmh\":%.0f,\"mid\":%.2f,\"line\":%.2f,\"half\":%.1f,\"steer\":%.3f,\"gas\":%.2f,\"brake\":%.2f,\"gear\":%d,\"x\":%.1f,\"y\":%.1f,\"damage\":%d}\n",
            sit->currentTime, s, car->_laps, v * 3.6, fminf(vt * 3.6f, 360), mid, offs, hw, car->_steerCmd, acc, br, car->_gear, car->_pos_X, car->_pos_Y, car->_dammage);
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
