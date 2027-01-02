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
struct Pt { Vector3 p; float w, v; bool air; };
std::vector<Pt> path;
int at = 0, resets = 0;
bool looped = false, ready = false, over = false;
double t = 0, tGood = 0, tLog = 0, tReset = -9;
float farthest = 0, steerOld = 0;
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
			path.push_back({r->interpolate(s, a), r->interpWidth(s, a), 99.f, r->getPoint(s).isnt()});
	}	}
	if (path.size() < 10)  return;
	//  way round: the one the car looks at
	int b = 0;  float bd = 1e9;
	for (int i = 0; i < (int)path.size(); ++i)
	{	float d = path[i].p.squaredDistance(pos);  if (d < bd) { bd = d;  b = i; }  }
	Vector3 dir = path[idx(b + 5)].p - path[idx(b - 5)].p;
	if (dir.dotProduct(fwd) < 0)
	{	std::reverse(path.begin(), path.end());  b = path.size() - 1 - b;  }
	at = b;
	//  how fast through each bend, then brake in time
	const float grip = envf("SR_GRIP", 9.f), brake = envf("SR_BRAKE", 6.f), vmax = envf("SR_VMAX", 38.f), vmin = envf("SR_VMIN", 7.f);
	int N = path.size();
	for (int i = 0; i < N; ++i)
	{
		const int H = 6;
		Vector3 a = path[i].p - path[idx(i - H)].p, c = path[idx(i + H)].p - path[i].p;
		a.y = 0;  c.y = 0;
		float la = a.length(), lc = c.length();
		float v = vmax;
		if (la > 1 && lc > 1)
		{	float ang = acosf(max(-1.f, min(1.f, a.dotProduct(c) / (la * lc))));
			float cur = ang / (0.5f * (la + lc));
			v = min(vmax, sqrtf(grip / max(cur, 1e-4f)));
		}
		path[i].v = max(vmin, v);
	}
	for (int k = 0; k < (looped ? 2 : 1); ++k)
	for (int i = N - 2; i >= 0; --i)
		path[i].v = min(path[i].v, sqrtf(path[i+1].v * path[i+1].v + 2 * brake * STEP));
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
	int b = at;  float bd = 1e9;
	int back = t - tReset < 1.0 ? 400 : 15, ahead = t - tReset < 1.0 ? 60 : 50;
	for (int i = at - back; i <= at + ahead; ++i)
	{	float d = path[idx(i)].p.squaredDistance(pos);  if (d < bd) { bd = d;  b = idx(i); }  }
	at = b;

	float speed = vel.length(), sdir = vel.dotProduct(fwd);
	//  steer to a point ahead
	float look = max(6.f, min(30.f, envf("SR_LOOK0", 5.f) + envf("SR_LOOK", 0.45f) * speed));
	Vector3 to = path[idx(at + int(look / STEP))].p - pos;
	Vector3 side = fwd.crossProduct(up);  side.normalise();
	float x = to.dotProduct(side), z = to.dotProduct(fwd);
	float ang = atan2f(x, max(0.1f, z));
	if (z < 0)  ang = x > 0 ? 1.5f : -1.5f;
	float st = ang * envf("SR_STEER", 2.2f);
	float mx = max(0.25f, 1.f - speed * 0.018f);
	st = max(-mx, min(mx, st));
	float ds = dt * 6.f;  st = steerOld + max(-ds, min(ds, st - steerOld));  steerOld = st;

	//  speed
	float want = path[at].v;
	for (int i = 1; i < 6; ++i)  want = min(want, path[idx(at + i)].v + 1.f);
	float offr = max(0.f, sqrtf(bd) - 0.5f * path[at].w);
	if (offr > 2.f)  want = min(want, 12.f);
	float e = want - speed;
	in[CARINPUT::THROTTLE] = e > 0 ? min(1.f, 0.35f + e * 0.3f) : 0.f;
	in[CARINPUT::BRAKE] = e < -1.5f ? min(1.f, -e * 0.15f) : 0.f;
	//  stuck: first drive backwards a little, then the game's own "back to the last checkpoint" key
	static double tRev = -9;
	float prog = cm->iNumChks + 0.f;
	static int chkOld = -1;  static Vector3 pOld = pos;
	if (pos.distance(pOld) > 4.f || cm->iNumChks != chkOld) { if (t - tReset > 2.0) tGood = t;  pOld = pos;  chkOld = cm->iNumChks; }
	static double tChk = 0;  static int chk2 = -1;
	if (cm->iNumChks != chk2) { chk2 = cm->iNumChks;  tChk = t;  }
	if (t - tGood > 2.5 && t - tRev > 6)  tRev = t;
	if (t - tRev < 1.5)
	{	in[CARINPUT::THROTTLE] = 0;  in[CARINPUT::BRAKE] = 1.f;  st = -st;  }
	bool upside = up.y < 0.2f && speed < 3.f;
	static double tUp = 0;  if (!upside)  tUp = t;
	if ((t - tGood > 6.0 || t - tUp > 2.0 || pos.y < -400) && t - tReset > 4.0)
	{	in[CARINPUT::LAST_CHK] = 1.f;  tReset = t;  tGood = t;  ++resets;
		fprintf(out, "{\"ev\":\"reset\",\"t\":%.1f,\"chk\":%d,\"at\":%d,\"x\":%.1f,\"y\":%.1f,\"z\":%.1f}\n", t, cm->iNumChks, at, pos.x, pos.y, pos.z);  fflush(out);  }
	in[CARINPUT::STEER_RIGHT] = st > 0 ? st : 0;
	in[CARINPUT::STEER_LEFT] = st < 0 ? -st : 0;

	int lap = app->pGame->timer.GetCurrentLap(0), nc = app->scn->road->mChks.size();
	if (t - tLog > 0.5)
	{	tLog = t;
		fprintf(out, "{\"t\":%.1f,\"chk\":%d,\"at\":%d,\"off\":%.1f,\"v\":%.1f,\"want\":%.1f,\"st\":%.2f,\"up\":%.2f,\"x\":%.1f,\"y\":%.1f,\"z\":%.1f}\n",
			t, cm->iNumChks, at, sqrtf(bd), sdir, want, st, up.y, pos.x, pos.y, pos.z);  fflush(out);  }
	float limit = envf("SR_LIMIT", 300.f);
	if (lap >= 1 || t > limit || t - tChk > 60 || resets > 15)
	{	over = true;
		fprintf(out, "{\"ev\":\"end\",\"done\":%d,\"t\":%.2f,\"chk\":%d,\"of\":%d,\"resets\":%d}\n", lap >= 1, t, cm->iNumChks, nc, resets);
		fflush(out);  }
}
#endif
