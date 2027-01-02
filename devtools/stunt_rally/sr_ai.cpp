// AI driver for Stunt Rally 3 (dev only), copied to src/vdrift/ of the game source. Written for BOT-MMORPG-AI, GPL-3.0-or-later like the game.
// It reads the road's own middle line, its own position and speed, and gives steering, gas and brake like a player.
#ifndef SR_EDITOR
#include "pch.h"
#include "sr_ai.h"
#include "CGame.h"
#include "CScene.h"
#include "CarModel.h"
#include "Road.h"
#include "Axes.h"
#include "SceneXml.h"
#include "settings.h"
#include "car.h"
#include "game.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>
using namespace Ogre;
using std::max; using std::min;

static float envf(const char* n, float d) { const char* s = getenv(n); return s ? atof(s) : d; }
bool srAiOn() { static bool on = getenv("SR_AI") != nullptr; return on; }

namespace {
struct Pt { Vector3 p; float w, v; Vector3 up; };
struct Hit { int at; float shift; double t; };
std::vector<Hit> hits;  // places where it crashed this lap, and which way to go around
std::vector<Pt> path;
int at = 0, resets = 0, from = 0;
std::vector<int> chkRel;  // checkpoints in driving order, metres of road after the start
bool looped = false, ready = false, over = false;
double t = 0, tGood = 0, tLog = 0, tReset = -9;
float steerOld = 0;
const float STEP = 1.f;
FILE* out = nullptr;

int idx(int i) { int n = path.size(); return looped ? ((i % n) + n) % n : max(0, min(n - 1, i)); }

void build(App* app, const Vector3& pos, const Vector3& fwd)
{
	SplineRoad* r = app->scn->road;
	path.clear();  looped = r->isLooped;
	int n = r->getNumPoints(), segs = looped ? n : n - 1;
	for (int s = 0; s < segs; ++s)
	{
		int k = max(1, int(r->GetSegLen(s) / STEP));
		for (int j = 0; j < k; ++j)
		{	float a = float(j) / k;
			//  which way is up on the road there (banked roads)
			SplinePoint &p0 = r->getPoint(s), &p1 = r->getPoint(r->getNext(s));
			Vector3 tg = r->interpolate(s, min(1.f, a + 0.05f)) - r->interpolate(s, max(0.f, a - 0.05f));
			Vector3 sd = SplineBase::GetRot(p0.aYaw, p0.aRoll) * (1 - a) + SplineBase::GetRot(p1.aYaw, p1.aRoll) * a;
			Vector3 u = tg.crossProduct(sd);
			if (u.length() < 1e-4f || (p0.onTer && p1.onTer))  u = Vector3::UNIT_Y;
			u.normalise();  if (u.y < 0)  u = -u;
			path.push_back({r->interpolate(s, a), r->interpWidth(s, a), 99.f, u});
	}	}
	if (path.size() < 10)  return;
	//  way round: the one the car looks at
	int b = 0;  float bd = 1e9;
	for (int i = 0; i < (int)path.size(); ++i)
	{	float d = path[i].p.squaredDistance(pos);  if (d < bd) { bd = d;  b = i; }  }
	Vector3 dir = path[idx(b + 5)].p - path[idx(b - 5)].p;
	if (dir.dotProduct(fwd) < 0)
	{	std::reverse(path.begin(), path.end());  b = path.size() - 1 - b;  }
	at = from = b;
	//  the checkpoints in the order we drive them
	chkRel.clear();
	int nc = r->mChks.size(), N0 = path.size(), prev = 0;
	bool rev = app->pSet->game.track_reversed;
	int c = rev ? r->iChkId1Rev : r->iChkId1, inc = (rev ? -1 : 1) * r->iDir;
	for (int k = 0; k < nc; ++k, c = (c + inc + nc) % nc)
	{	int best = prev;  float d = 1e9;
		for (int i = prev; i < (looped ? N0 : N0 - b); ++i)
		{	float e = path[idx(b + i)].p.distance(r->mChks[c].pos);
			if (e < d) { d = e;  best = i; }
			if (d < 0.5f * r->mChks[c].r && e > d + 20.f)  break;  }  // the first time the road comes by
		chkRel.push_back(prev = best);
	}
	//  how fast through each bend, then brake in time
	const float grip = envf("SR_GRIP", 6.f), brake = envf("SR_BRAKE", 4.f), vmax = envf("SR_VMAX", 38.f), vmin = envf("SR_VMIN", 5.f);
	int N = path.size();
	for (int i = 0; i < N; ++i)
	{
		//  bend measured sideways to the road in 3D: a steep hill is not a bend
		const int H = 5;
		Vector3 a = path[i].p - path[idx(i - H)].p, c = path[idx(i + H)].p - path[i].p;
		float la = a.length(), lc = c.length();
		float v = vmax;
		if (la > 1 && lc > 1)
		{	a /= la;  c /= lc;
			Vector3 tg = a + c, sd = tg.crossProduct(Vector3::UNIT_Y);
			if (sd.length() > 0.1f)
			{	sd.normalise();
				float turn = (c - a).dotProduct(sd), cur = fabsf(turn) / (0.5f * (la + lc));
				Vector3 u = path[i].up;
				float in = u.dotProduct(turn > 0 ? sd : -sd);  // leaning into the bend helps, out of it hurts
				float g = max(3.f, grip + envf("SR_BANK", 0.8f) * 9.8f * in / max(0.35f, u.y));
				v = min(vmax, sqrtf(g / max(cur, 1e-4f)));
			}
			//  hilltop: do not take off much faster than gravity pulls back
			float top = (a.y - c.y) / (0.5f * (la + lc));
			if (top > 1e-4f)  v = min(v, max(envf("SR_TOPMIN", 14.f), sqrtf(envf("SR_TOP", 18.f) / top)));
		}
		path[i].v = max(vmin, v);
	}
	//  run-up: speed needed at the foot of a steep climb
	const float climb = envf("SR_CLIMB", 0.6f);
	for (int i = 0; i < N; ++i)
	{	float need = 0;
		for (int j = 10; j <= 60; j += 5)
		{	float h = path[idx(i + j)].p.y - path[i].p.y;
			if (h > 0.45f * j)  need = max(need, 2 * 9.8f * climb * h);  }
		path[i].v = max(path[i].v, min(vmax, sqrtf(need)));
	}
	for (int k = 0; k < (looped ? 2 : 1); ++k)
	for (int i = N - 2; i >= 0; --i)
		path[i].v = min(path[i].v, sqrtf(path[i+1].v * path[i+1].v + 2 * brake * STEP));
	//  the simple comparison driver: one speed everywhere, never looks at the bends
	if (getenv("SR_FIXED"))
		for (auto& p : path)  p.v = envf("SR_FIXED", 15.f);
	fprintf(out, "{\"ev\":\"start\",\"points\":%d,\"looped\":%d,\"start\":%d,\"off\":%.1f,\"checks\":%d}\n", N, looped, b, sqrtf(bd), (int)r->mChks.size());
	fflush(out);
}
}

void srAiInputs(App* app, CAR& car, std::vector<float>& in, double dt, bool waiting)
{
	if (car.id != 0 || !app->scn || !app->scn->road || app->carModels.empty())  return;
	if (!out)
	{	const char* f = getenv("SR_OUT");  out = fopen(f ? f : "/dev/null", "w");  }
	CarModel* cm = app->carModels[0];
	Vector3 pos;  Axes::toOgre(pos, car.GetPosition());
	MATHVECTOR<float,3> fv(1,0,0), uv(0,0,1);
	QUATERNION<float> q = car.GetOrientation();
	q.RotateVector(fv);  q.RotateVector(uv);
	Vector3 fwd = Axes::toOgre(fv), up = Axes::toOgre(uv), vel = Axes::toOgre(car.GetVelocity());
	for (auto& x : in)  x = 0.f;
	if (waiting)  return;
	if (!ready)
	{	build(app, pos, fwd);  ready = true;  t = tGood = 0;  }
	if (path.size() < 10 || over)
	{	in[CARINPUT::HANDBRAKE] = 1.f;  return;  }
	t += dt;

	//  where on the road: near the last place, same height counts (loops and bridges)
	//  only a short way ahead: in a hairpin the other side of the road is close too
	static float offOld = 0;
	int b = at;  float bd = 1e9;
	int back = t - tReset < 1.0 ? 60 : 15, ahead = offOld > 12.f ? 50 : 8;
	for (int i = at - back; i <= at + ahead; ++i)
	{	float d = path[idx(i)].p.squaredDistance(pos);  if (d < bd) { bd = d;  b = idx(i); }  }
	at = b;  offOld = sqrtf(bd);

	float speed = vel.length(), sdir = vel.dotProduct(fwd);
	//  steer to a point ahead
	float look = max(6.f, min(30.f, envf("SR_LOOK0", 5.f) + envf("SR_LOOK", 0.45f) * speed));
	int ti = idx(at + int(look / STEP));
	Vector3 tp = path[ti].p, tdir = path[idx(ti + 2)].p - path[idx(ti - 2)].p, tside = tdir.crossProduct(Vector3::UNIT_Y);
	tside.normalise();
	//  crashed here before? go around
	float slow = 99.f;
	for (auto& h : hits)
	{	int d = ti - h.at;
		if (abs(d) < 14)  tp += tside * h.shift;
		d = h.at - at;
		if (d > -6 && d < 25)  slow = 11.f;
	}
	Vector3 to = tp - pos;
	Vector3 side = fwd.crossProduct(up);  side.normalise();
	float x = to.dotProduct(side), z = to.dotProduct(fwd);
	float ang = atan2f(x, max(0.1f, z));
	if (z < 0)  ang = x > 0 ? 1.5f : -1.5f;
	float st = ang * envf("SR_STEER", 2.2f);
	float mx = max(0.25f, 1.f - speed * envf("SR_CAP", 0.018f));
	st = max(-mx, min(mx, st));
	float ds = dt * 6.f;  st = steerOld + max(-ds, min(ds, st - steerOld));  steerOld = st;

	//  speed
	float want = path[at].v;
	static float vOld = 0;  static double tv = 0;
	if (t - tv > 0.1)
	{	if (vOld - speed > 5.f && t - tReset > 1.5)
		{	Vector3 pd = path[idx(at + 2)].p - path[idx(at - 2)].p, ps = pd.crossProduct(Vector3::UNIT_Y);  ps.normalise();
			float o = (pos - path[at].p).dotProduct(ps), w = envf("SR_AROUND", 0.3f) * path[at].w;
			Hit* f = nullptr;
			for (auto& h : hits)  if (abs(h.at - at) < 15)  f = &h;
			if (!f)  hits.push_back({at, o > 0 ? -w : w, t});
			else if (t - f->t > 3)  {  f->shift = -1.25f * f->shift;  f->t = t;  }
			fprintf(out, "{\"ev\":\"hit\",\"t\":%.1f,\"at\":%d,\"side\":%.1f,\"speed\":%.1f}\n", t, at, o, vOld);  }
		vOld = speed;  tv = t;  }
	for (int i = 1; i < 6; ++i)  want = min(want, path[idx(at + i)].v + 1.f);
	float offr = max(0.f, sqrtf(bd) - 0.5f * path[at].w);
	if (offr > 2.f && path[at].up.y > 0.8f)  want = min(want, 12.f);
	want = min(want, slow);
	float e = want - speed;
	in[CARINPUT::THROTTLE] = e > 0 ? min(1.f, 0.35f + e * 0.3f) : 0.f;
	in[CARINPUT::BRAKE] = e < -0.7f ? min(1.f, -e * 0.25f) : 0.f;
	//  stuck: first drive backwards a little, then the game's own "back to the last checkpoint" key
	static double tRev = -9;
	static int chkOld = -1;  static Vector3 pOld = pos;
	if (pos.distance(pOld) > 4.f || cm->iNumChks != chkOld) { if (t - tReset > 2.0) tGood = t;  pOld = pos;  chkOld = cm->iNumChks; }
	static double tChk = 0;  static int chk2 = -1;
	if (cm->iNumChks != chk2) { chk2 = cm->iNumChks;  tChk = t;  }
	if (t - tGood > 2.5 && t - tRev > 6)  tRev = t;
	if (t - tRev < 1.5)
	{	in[CARINPUT::THROTTLE] = 0;  in[CARINPUT::BRAKE] = 1.f;  st = -st;  }
	bool upside = up.y < 0.2f && speed < 3.f;
	if (up.y < 0.5f && speed < 4.f)
		in[CARINPUT::FLIP] = side.y > 0 ? envf("SR_FLIP", 1.f) : -envf("SR_FLIP", 1.f);
	static double tUp = 0;  if (!upside)  tUp = t;
	//  drove past a checkpoint without touching it?
	int N = path.size(), rel = looped ? ((at - from) % N + N) % N : at - from, k = cm->iNumChks;
	bool missed = k < (int)chkRel.size() && rel > chkRel[k] + 30 && rel < chkRel[k] + 300;
	if ((t - tGood > 6.0 || t - tUp > 4.0 || missed) && t - tReset > 4.0)
	{	in[CARINPUT::LAST_CHK] = 1.f;  tReset = t;  tGood = t;  ++resets;  tRev = -9;  steerOld = 0;
		at = idx(from + (k > 0 ? chkRel[k-1] : 0));
		fprintf(out, "{\"ev\":\"reset\",\"missed\":%d,\"t\":%.1f,\"chk\":%d,\"at\":%d,\"x\":%.1f,\"y\":%.1f,\"z\":%.1f}\n", missed, t, cm->iNumChks, at, pos.x, pos.y, pos.z);  fflush(out);  }
	in[CARINPUT::STEER_RIGHT] = st > 0 ? st : 0;
	in[CARINPUT::STEER_LEFT] = st < 0 ? -st : 0;

	int lap = app->pGame->timer.GetCurrentLap(0), nc = app->scn->road->mChks.size();
	if (t - tLog > 0.5)
	{	tLog = t;
		fprintf(out, "{\"t\":%.1f,\"chk\":%d,\"at\":%d,\"off\":%.1f,\"v\":%.1f,\"want\":%.1f,\"dmg\":%.0f,\"st\":%.2f,\"up\":%.2f,\"x\":%.1f,\"y\":%.1f,\"z\":%.1f}\n",
			t, cm->iNumChks, at, sqrtf(bd), sdir, want, car.dynamics.fDamage, st, up.y, pos.x, pos.y, pos.z);  fflush(out);  }
	float limit = envf("SR_LIMIT", 300.f);
	if (lap >= 1 || t > limit || t - tChk > 60 || resets > 3 || car.dynamics.fDamage >= 100.f)
	{	over = true;
		fprintf(out, "{\"ev\":\"end\",\"done\":%d,\"t\":%.2f,\"chk\":%d,\"of\":%d,\"resets\":%d,\"dmg\":%.0f}\n", lap >= 1, t, cm->iNumChks, nc, resets, car.dynamics.fDamage);
		fflush(out);  }
}
#endif

//  Film: one game step, one picture. SR_FILM=<command that reads raw RGB pictures>, SR_FPS=30
#ifndef SR_EDITOR
#include <dlfcn.h>
#include <OgreWindow.h>
bool srFilmOn() { static bool on = getenv("SR_FILM") != nullptr; return on; }
double srFilmDt() { return 1.0 / envf("SR_FPS", 30.f); }

void srFilmStep(App* app)
{
	if (app->bLoading || !app->pGame || app->iLoad1stFrames != -2)  return;
	static FILE* pipe = nullptr;  static int tail = 0;  static std::vector<unsigned char> px;
	static auto get = (void* (*)(const unsigned char*))dlsym(RTLD_DEFAULT, "glXGetProcAddressARB");
	if (ready)
	{	//  the picture on the screen now
		typedef void (*ReadP)(int, int, int, int, unsigned, unsigned, void*);  typedef void (*One)(unsigned);
		typedef void (*Two)(unsigned, unsigned);  typedef void (*GetI)(unsigned, int*);  typedef void (*Store)(unsigned, int);
		static auto rd = (ReadP)get((const unsigned char*)"glReadPixels");
		static auto rb = (One)get((const unsigned char*)"glReadBuffer");
		static auto bf = (Two)get((const unsigned char*)"glBindFramebuffer");
		static auto gi = (GetI)get((const unsigned char*)"glGetIntegerv");
		static auto ps = (Store)get((const unsigned char*)"glPixelStorei");
		int w = app->mWindow->getWidth(), h = app->mWindow->getHeight(), old = 0, pbo = 0;
		px.resize(w * h * 3);
		gi(0x8CAA, &old);  gi(0x88ED, &pbo);
		bf(0x8CA8, 0);  rb(0x0404);  // read framebuffer 0, front
		if (pbo)  ((Two)get((const unsigned char*)"glBindBuffer"))(0x88EB, 0);
		ps(0x0D05, 1);
		rd(0, 0, w, h, 0x1907, 0x1401, px.data());
		if (pbo)  ((Two)get((const unsigned char*)"glBindBuffer"))(0x88EB, pbo);
		bf(0x8CA8, old);
		if (!pipe)  {  setenv("SR_SIZE", (std::to_string(w) + "x" + std::to_string(h)).c_str(), 1);  pipe = popen(getenv("SR_FILM"), "w");  }
		if (pipe)  fwrite(px.data(), 1, px.size(), pipe);
		if (over && ++tail > 2 * envf("SR_FPS", 30.f))  {  pclose(pipe);  _exit(0);  }
	}
	app->pGame->OneLoop(srFilmDt());
}
#endif
