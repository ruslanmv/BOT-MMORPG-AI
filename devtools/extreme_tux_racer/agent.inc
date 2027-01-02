// Practice mode for Extreme Tux Racer: the real physics without a picture, with the players inside.
// Included at the end of racing.cpp so that it presses the same controls as a person. Commands come on stdin.
#include "font.h"
#include "score.h"
#include "translation.h"
#include "event.h"
#include "particles.h"
#include "spx.h"
#include <cstdio>
#include <cmath>
#include <iostream>
#include <sstream>
#include <fstream>
#include <GL/gl.h>

bool g_coll_reset = false;
extern bool g_practice;
static FILE* film_pipe = nullptr;
static const float DT = 1.f / 60.f;
static const int EVERY = 6;            // ten choices a second
static const int HID = 24, ACT = 4;
static const double PI = 3.14159265358979;
static const int NANG = 7, NDIST = 4, NFISH = 4, NOBS = 10 + NANG * NDIST * 2 + NANG + NFISH * 3;
static const double ANG[NANG] = {-50, -28, -12, 0, 12, 28, 50};
static const double DIST[NDIST] = {5, 11, 20, 34};
static const int NPAR = NOBS * HID + HID + HID * ACT + ACT;
static std::vector<float> weights(NPAR, 0.f);

void agent_frame() {
	if (!film_pipe) return;
	static std::vector<unsigned char> buf;
	int w = Winsys.resolution.width, h = Winsys.resolution.height;
	buf.resize(w * h * 3);
	glPixelStorei(GL_PACK_ALIGNMENT, 1);
	glReadPixels(0, 0, w, h, GL_RGB, GL_UNSIGNED_BYTE, buf.data());
	fwrite(buf.data(), 1, buf.size(), film_pipe);
}

struct Heading { double fx, fz, rx, rz, speed; };
static Heading heading(const CControl* c) {
	Heading h;
	double n = std::hypot(c->cvel.x, c->cvel.z);
	if (n < 0.3) { h.fx = 0; h.fz = -1; } else { h.fx = c->cvel.x / n; h.fz = c->cvel.z / n; }
	h.rx = -h.fz; h.rz = h.fx; h.speed = c->cvel.Length();
	return h;
}

struct Fish { double f, r, cost; };
void map_course();
void things_ahead(double z, std::vector<int>& trees, std::vector<int>& items);
static void near_things(const CControl* c, const Heading& h, std::vector<Fish>& fish, std::vector<Fish>& trees) {
	fish.clear(); trees.clear();
	static std::vector<int> ti, ii;
	things_ahead(c->cpos.z, ti, ii);
	for (int i : ii) {
		auto& it = Course.NocollArr[i];
		if (it.collectable != 1) continue;
		double dx = it.pt.x - c->cpos.x, dz = it.pt.z - c->cpos.z;
		if (std::fabs(dz) > 45 || std::fabs(dx) > 45) continue;
		double f = dx * h.fx + dz * h.fz, r = dx * h.rx + dz * h.rz;
		if (f < 0.5 || f > 45) continue;
		double a = std::fabs(std::atan2(r, f));
		if (a > 1.1) continue;
		fish.push_back({f, r, std::hypot(f, r) * (1 + 2 * a)});
	}
	std::sort(fish.begin(), fish.end(), [](const Fish& a, const Fish& b) { return a.cost < b.cost; });
	for (int i : ti) {
		auto& it = Course.CollArr[i];
		double dx = it.pt.x - c->cpos.x, dz = it.pt.z - c->cpos.z;
		if (std::fabs(dz) > 36 || std::fabs(dx) > 36) continue;
		double f = dx * h.fx + dz * h.fz, r = dx * h.rx + dz * h.rz;
		if (f < -1 || f > 36) continue;
		trees.push_back({f, r, it.diam / 2 + 0.9});
	}
}

static double friction(double x, double z) {
	int t = Course.GetTerrainIdx(x, z, 0.5);
	return t < 0 ? 0.3 : Course.TerrList[t].friction;
}

static void observe(const CControl* c, const Heading& h, const std::vector<Fish>& fish, const std::vector<Fish>& trees, double s, double lastturn, float* o) {
	int k = 0;
	const TVector2d& size = Course.GetDimensions();
	double bw = (size.x - Course.GetPlayDimensions().x) / 2;
	double left = (c->cpos.x - bw) / 20, right = (size.x - bw - c->cpos.x) / 20;
	double ground = Course.FindYCoord(c->cpos.x, c->cpos.z);
	double yaw = std::atan2(h.fx, -h.fz);
	o[k++] = h.speed / 20; o[k++] = c->cvel.y / 10; o[k++] = c->cairborne ? 1 : 0; o[k++] = std::min(3.0, (c->cpos.y - ground) / 3);
	o[k++] = std::sin(yaw) * s; o[k++] = std::cos(yaw);
	o[k++] = std::min(1.0, s > 0 ? left : right); o[k++] = std::min(1.0, s > 0 ? right : left);
	o[k++] = lastturn * s; o[k++] = c->jump_charging ? 1 : 0;
	for (int a = 0; a < NANG; a++) {
		double w = ANG[a] * s * PI / 180, dx = h.fx * std::cos(w) + h.rx * std::sin(w), dz = h.fz * std::cos(w) + h.rz * std::sin(w);
		double clear = 35;
		for (auto& t : trees) {
			double f = t.f * std::cos(w) + t.r * std::sin(w), r = -t.f * std::sin(w) + t.r * std::cos(w);
			if (f > 0 && std::fabs(r) < t.cost) clear = std::min(clear, f);
		}
		o[k++] = 1 - clear / 35;
		for (int d = 0; d < NDIST; d++) {
			double x = clamp(0.01, c->cpos.x + dx * DIST[d], size.x - 0.01), z = clamp(-size.y + 0.01, c->cpos.z + dz * DIST[d], -0.01);
			o[k++] = clamp(-3.0, (Course.FindYCoord(x, z) - ground) / DIST[d] * 2 + 1, 3.0);
			o[k++] = friction(x, z) * 2;
		}
	}
	for (int i = 0; i < NFISH; i++) {
		bool is = i < (int)fish.size();
		o[k++] = is ? 1 : 0; o[k++] = is ? fish[i].f / 20 : 0; o[k++] = is ? s * fish[i].r / 8 : 0;
	}
}

static void forward(const float* w, const float* o, double* out) {
	double hid[HID];
	for (int j = 0; j < HID; j++) {
		double v = w[NOBS * HID + j];
		const float* row = w + j * NOBS;
		for (int i = 0; i < NOBS; i++) v += row[i] * o[i];
		hid[j] = std::tanh(v);
	}
	const float* w2 = w + NOBS * HID + HID;
	for (int a = 0; a < ACT; a++) {
		double v = w2[HID * ACT + a];
		for (int j = 0; j < HID; j++) v += w2[a * HID + j] * hid[j];
		out[a] = v;
	}
}

struct Act { double turn; bool paddle, brake, charge; };
static double rule_p[6] = {12, 3.0, 14, 60, 1, 0};   // look-ahead, gain, paddle below this speed, unused ...

// A teacher that looks ahead: it copies the moment, tries many short futures in the game's own physics and takes the best first step.
static void press(Act a);
struct Look { double first, second, third, t1, t2; };    // headings (radians from downhill), and until when
static double hold(const CControl* c, double want) {
	Heading h = heading(c);
	double yaw = std::atan2(h.fx, -h.fz), d = want - yaw;
	while (d > PI) d -= 2 * PI;
	while (d < -PI) d += 2 * PI;
	return clamp(-1.0, 1.5 * d, 1.0);
}
static double future(const Look& k, double seconds, const CControl& c0, double t0, int herring0, double goal, bool wild) {
	CControl* c = g_game.player->ctrl;
	double v = 0, far = c->cpos.z;
	int got = herring0;
	int n = (int)(seconds * 60);
	for (int i = 0; i < n; i++) {
		double t = i / 60.0;
		if (i % 3 == 0) { Act a = {hold(c, t < k.t1 ? k.first : t < k.t2 ? k.second : k.third), c->cvel.Length() < 14, false, false}; press(a); }
		double y = Course.FindYCoord(c->cpos.x, c->cpos.z);
		CalcTrickControls(c, DT, c->cpos.y > y + JUMP_MAX_START_HEIGHT);
		CalcSteeringControls(c, DT);
		c->UpdatePlayerPos(DT);
		g_game.time += DT;
		if (g_game.herring > got) { v += 7 * (g_game.herring - got) * (1 - 0.3 * t / seconds); got = g_game.herring; }
		if (c->cpos.z < far) far = c->cpos.z;
		if (-c->cpos.z > goal - 2) { v += 15 * (seconds - t); break; }
	}
	(void)c0; (void)t0;
	return wild ? 0.3 * v - far - 0.1 * c->cpos.z : v - 0.7 * c->cpos.z - 0.3 * far + 1.0 * -c->cvel.z;
}
static unsigned plan_rng = 1;
static double plan_calm = std::getenv("ETR_CALM") ? std::atof(std::getenv("ETR_CALM")) : 0;   // metres charged for every radian of turning
static std::vector<std::pair<double, double>> plan_tried;      // (heading, value) of every future tried at the last look ahead
static void plan_ways(const CControl* c, float* out) {         // how good are nine ways, seen from where the penguin slides now: shares that add up to 1
	static const double WAY[9] = {-80, -50, -30, -15, 0, 15, 30, 50, 80};
	Heading h = heading(c);
	double yaw = std::atan2(h.fx, -h.fz), top[9], best = -1e9, sum = 0;
	for (double& t : top) t = -1e9;
	for (auto& q : plan_tried) {
		double d = (q.first - yaw) * 180 / PI;
		while (d > 180) d -= 360;
		while (d < -180) d += 360;
		int k = 0;
		for (int i = 1; i < 9; i++) if (std::fabs(WAY[i] - d) < std::fabs(WAY[k] - d)) k = i;
		top[k] = std::max(top[k], q.second); best = std::max(best, q.second);
	}
	for (int i = 0; i < 9; i++) { out[i] = top[i] < -1e8 ? 0.f : (float)std::exp((top[i] - best) / 5); sum += out[i]; }
	for (int i = 0; i < 9; i++) out[i] = sum > 0 ? out[i] / sum : i == 4;
}
static Act plan() {
	static Look best = {0, 0, 0, 1, 2};
	static double at = -1;
	CControl* c = g_game.player->ctrl;
	double now = g_game.time;
	if (now < at || now - at > 0.19) {
		best.t1 -= now - at; best.t2 -= now - at;
		bool fresh = now < at || at < 0; at = now;
		const CControl c0 = *c;
		const float time0 = g_game.time; const int her0 = g_game.herring; const bool prac0 = g_practice, fin0 = g_game.finish;
		static std::vector<int> items; items.resize(Course.NocollArr.size());
		for (size_t i = 0; i < items.size(); i++) items[i] = Course.NocollArr[i].collectable;
		const double goal = Course.GetPlayDimensions().y;
		g_practice = true;
		plan_tried.clear();
		auto r = [&]() { plan_rng = plan_rng * 1103515245u + 12345u; return ((plan_rng >> 16) & 32767) / 32767.0; };
		double top = -1e9; Look pick = best;
		bool wild = false;
		static double far = 0, far_at = 0, wild_until = -1, new_at = 0;      // no new metres for 6 seconds: plan an escape and follow it
		if (fresh) { far = 0; far_at = new_at = now; wild_until = -1; }
		if (-c0.cpos.z > far + 3) { far = -c0.cpos.z; far_at = new_at = now; }
		if (now - new_at > 24 && now - new_at < 34) { best.t2 = 0; return {0, false, true, false}; }   // give up here: stand still, then the "put me back" key is pressed
		if (now - new_at >= 34) new_at = far_at = now;
		auto attempt = [&](const Look& k, double seconds, double bonus) {
			g_coll_reset = true;
			double v = future(k, seconds, c0, 0, her0, goal, wild) + bonus - (wild ? 0 : plan_calm * (std::fabs(k.first) + std::fabs(k.second) + std::fabs(k.second - k.first)));
			if (g_game.herring != her0) for (size_t i = 0; i < items.size(); i++) Course.NocollArr[i].collectable = items[i];
			*c = c0; g_game.time = time0; g_game.herring = her0; g_game.finish = fin0;
			if (v > top) { top = v; pick = k; }
			plan_tried.push_back({k.first, v});
		};
		auto deg = [](double d) { return d * PI / 180; };
		if (now < wild_until && best.t2 > 0) return {hold(c, best.t1 > 0 ? best.first : best.second), c->cvel.Length() < 14, false, false};
		if (!fresh) attempt(best, 4, 5.0);                       // going on as planned is a little better than changing one's mind
		const double A[] = {-80, -50, -30, -15, 0, 15, 30, 50, 80}, B[] = {-40, 0, 40};
		for (double a : A) for (double b : B) attempt({deg(a + 8 * r() - 4), deg(b + 10 * r() - 5), 0, 0.5 + 0.7 * r(), 2.4}, 4, 0);
		if (now - far_at > 6) {
			top = -1e9; wild = true; plan_tried.clear();
			for (int i = 0; i < 160; i++) attempt({deg(360 * r() - 180), deg(300 * r() - 150), deg(140 * r() - 70), 0.5 + 4 * r(), 4.5 + 4 * r()}, 14, 0);
			plan_tried.assign(1, {pick.first, 0}); wild_until = now + pick.t2; far_at = now + pick.t2 - 3;
		} else if (top < -c0.cpos.z + 12) {                      // hardly any way ahead: try more
			for (int i = 0; i < 40; i++) attempt({deg(360 * r() - 180), deg(240 * r() - 120), deg(100 * r() - 50), 0.5 + 2 * r(), 3 + 2 * r()}, 4, 0);
		}
		g_coll_reset = true; g_practice = prac0;
		best = pick;
	}
	Act a = {hold(c, now - at < best.t1 ? best.first : now - at < best.t2 ? best.second : best.third), c->cvel.Length() < 14, false, false};
	return a;
}

static Act choose(const std::string& who, const float* w, const CControl* c, double lastturn, unsigned& rng) {
	Act a = {0, false, false, false};
	if (who == "plan") return plan();
	Heading h = heading(c);
	if (who == "straight") { a.paddle = h.speed < 14; a.turn = clamp(-1.0, -2 * std::atan2(h.fx, -h.fz), 1.0); return a; }
	if (who == "random") {
		auto r = [&]() { rng = rng * 1103515245u + 12345u; return ((rng >> 16) & 32767) / 32767.0; };
		a.turn = r() * 2 - 1; a.paddle = r() < 0.5; a.brake = r() < 0.1; a.charge = r() < 0.2; return a;
	}
	static std::vector<Fish> fish, trees;
	near_things(c, h, fish, trees);
	static std::ofstream lesson(getenv("ETR_LESSON") ? getenv("ETR_LESSON") : "/dev/null", std::ios::binary);
	if (who == "rule") {                       // steer to the nearest fish, around trees, back to the valley line otherwise
		double yaw = std::atan2(h.fx, -h.fz), want = -yaw * 0.7;
		for (auto& f : fish) { want = std::atan2(f.r, f.f); break; }
		double best = 1e9, pick = want;
		for (double b = -1.2; b <= 1.2; b += 0.1) {
			double t = want + b, clear = 30;
			for (auto& q : trees) {
				double ff = q.f * std::cos(t) + q.r * std::sin(t), rr = -q.f * std::sin(t) + q.r * std::cos(t);
				if (ff > 0 && std::fabs(rr) < q.cost + 0.2) clear = std::min(clear, ff);
			}
			double cost = std::fabs(b) + (clear < rule_p[0] ? (rule_p[0] - clear) * 0.3 : 0);
			if (cost < best) { best = cost; pick = t; }
		}
		a.turn = clamp(-1.0, pick * rule_p[1], 1.0);
		a.paddle = h.speed < rule_p[2];
		if (getenv("ETR_LESSON")) {
			float o[2 * NOBS + 2];
			observe(c, h, fish, trees, 1, lastturn, o); observe(c, h, fish, trees, -1, lastturn, o + NOBS);
			o[2 * NOBS] = a.turn; o[2 * NOBS + 1] = a.paddle; lesson.write((char*)o, sizeof o); lesson.flush();
		}
		return a;
	}
	float o[NOBS], m[NOBS];
	double p[ACT], q[ACT];
	observe(c, h, fish, trees, 1, lastturn, o);
	observe(c, h, fish, trees, -1, lastturn, m);
	forward(w, o, p); forward(w, m, q);
	a.turn = std::tanh(p[0] - q[0]);
	a.paddle = p[1] + q[1] > 0; a.brake = p[2] + q[2] > 1; a.charge = p[3] + q[3] > 1;
	return a;
}

struct Result { int finished; double time, dist, length; int fish; std::string why; int back = 0; };

static void press(Act a) {
	static const bool nojump = getenv("ETR_NOJUMP");   // the picture player may not use the jump key
	if (nojump) a.charge = false;
	stick_turn = std::fabs(a.turn) > 0.2; stick_turnfact = stick_turn ? (float)a.turn : 0.f;    // the joystick's own dead zone
	key_paddling = a.paddle; key_braking = a.brake; key_charging = a.charge;
}

// The game's own "put me back" key (R), as in reset.cpp: a second passes, then the last reset place behind, or 10 m back in the middle.
static void put_back() {
	CControl* c = g_game.player->ctrl;
	int b = -1;
	for (size_t i = 0; i < Course.NocollArr.size(); i++)
		if (Course.NocollArr[i].type.reset_point && Course.NocollArr[i].pt.z > c->cpos.z && (b == -1 || Course.NocollArr[i].pt.z < Course.NocollArr[b].pt.z)) b = (int)i;
	if (b == -1) { c->cpos.x = Course.GetDimensions().x / 2; c->cpos.z = std::min(c->cpos.z + 10, -1.0); }
	else { c->cpos.x = Course.NocollArr[b].pt.x; c->cpos.z = Course.NocollArr[b].pt.z; }
	c->view_init = false; c->Init(); g_game.time += 1;
}
struct Still {        // the same idea as Lost in devtools/tuxracer/eyes.py: nearly standing for 3 seconds
	double ok = 0;
	bool step(double speed, double t) { if (t < 4 || speed > 3.5) ok = t; if (t - ok > 3) { ok = t + 2; return true; } return false; }
};

static void restart(double shift, double from = 0) {
	CControl* c = g_game.player->ctrl;
	const TVector2d& p = Course.GetStartPoint();
	g_coll_reset = true;
	Course.FindYCoord(1.2345, -1.2345); Course.FindCourseNormal(1.2345, -1.2345);
	c->cpos.x = p.x + shift; c->cpos.z = p.y;
	if (from > 0) { c->cpos.x = Course.GetDimensions().x / 2 + shift; c->cpos.z = -from; }
	g_game.herring = 0; g_game.score = 0; g_game.time = 0; g_game.race_result = -1; g_game.raceaborted = false; g_game.finish = false;
	for (auto& it : Course.NocollArr) if (it.collectable != -1) it.collectable = 1;
	c->begin_jump = false; c->jump_start_time = 0; c->paddle_time = 0; c->view_init = false; c->is_paddling = false;
	c->turn_fact = c->turn_animation = 0;
	c->Init();
	Act none = {0, false, false, false}; press(none); trick_modifier = left_turn = right_turn = false; charge_start_time = 0;
}

static Result play(const std::string& who, const float* w, double shift, bool film, std::ostream* log, double patience = 15, double limit = 900, double from = 0, bool back = false) {
	CControl* c = g_game.player->ctrl;
	param.perf_level = film ? 4 : 1;
	g_practice = !film;
	restart(shift, from);
	Still still;
	if (film) {
		clear_particles(); set_view_mode(c, FOLLOW); SetCameraDistance(4.0); SetStationaryCamera(false); update_view(c, EPS);
		InitSnow(c); InitWind(); param.show_hud = true;
	}
	double goal = Course.GetPlayDimensions().y, best = from, mark = 0, last = 0;
	unsigned rng = 7 + (unsigned)std::lround(std::fabs(shift) * 1000);
	Result r = {0, 0, 0, goal, 0, "time"};
	for (int n = 0; n < (getenv("ETR_TICKS") ? atoi(getenv("ETR_TICKS")) : 60 * 900); n++) {
		if (n % EVERY == 0) { Act a = choose(who, w, c, last, rng); last = a.turn; press(a); if (log) *log << n << ' ' << c->cpos.x << ' ' << c->cpos.y << ' ' << c->cpos.z << ' ' << c->cvel.Length() << ' ' << a.turn << ' ' << a.paddle << a.brake << a.charge << ' ' << g_game.herring << '\n'; }
		if (film) Racing.Loop(DT);
		else {
			double y = Course.FindYCoord(c->cpos.x, c->cpos.z);
			CalcTrickControls(c, DT, c->cpos.y > y + JUMP_MAX_START_HEIGHT);
			CalcSteeringControls(c, DT);
			c->UpdatePlayerPos(DT);
			if (!g_game.finish) g_game.time += DT;
		}
		if (back && !g_game.finish && still.step(c->cvel.Length(), g_game.time)) { put_back(); r.back++; }
		double d = -c->cpos.z;
		if (g_game.finish || d >= goal) { r.finished = 1; r.why = "finish"; best = goal; if (g_game.finish) g_game.time += DT; break; }
		if (d > best + 3) { best = d; mark = g_game.time; }
		if (g_game.time > limit) { r.why = "slow"; break; }
		if (g_game.time - mark > patience) { r.why = "stuck"; break; }
	}
	if (film && r.finished) { g_game.finish = true; for (int i = 0; i < 90; i++) Racing.Loop(DT); g_game.finish = false; }
	r.time = g_game.time; r.dist = best; r.fish = g_game.herring;
	return r;
}

// Lessons for the picture player: 20 times a second the picture goes out, with what the teacher would do here; whoever drives answers with the keys.
static Result see(double shift, FILE* eyes, double patience, double limit, double from) {
	CControl* c = g_game.player->ctrl;
	param.perf_level = 1;
	g_practice = false;
	restart(shift, from); Still still;
	clear_particles(); set_view_mode(c, (TViewMode)param.view_mode); SetCameraDistance(4.0); SetStationaryCamera(false); update_view(c, EPS);
	InitSnow(c); InitWind(); param.show_hud = true;
	double goal = Course.GetPlayDimensions().y, best = from, mark = 0, last = 0;
	unsigned rng = 1;
	Result r = {0, 0, 0, goal, 0, "time"};
	std::vector<unsigned char> buf(Winsys.resolution.width * Winsys.resolution.height * 3);
	for (int n = 0;; n++) {
		Racing.Loop(DT);
		if (!g_game.finish && still.step(c->cvel.Length(), g_game.time)) { put_back(); r.back++; }
		double d = -c->cpos.z;
		if (d > best + 3) { best = d; mark = g_game.time; }
		bool end = g_game.finish || d >= goal || g_game.time > limit || g_game.time - mark > patience;
		if (n % 3 && !end) continue;
		r.finished = g_game.finish || d >= goal; if (r.finished) best = goal;
		r.why = r.finished ? "finish" : g_game.time > limit ? "slow" : end ? "stuck" : "";
		static const std::string teacher = getenv("ETR_TEACHER") ? getenv("ETR_TEACHER") : "net";
		Act t = choose(teacher, weights.data(), c, last, rng);
		float head[19] = {end ? 1.f : 0.f, (float)r.finished, g_game.time, (float)g_game.herring, (float)best, (float)c->cvel.Length(), (float)t.turn, t.paddle ? 1.f : 0.f, t.brake ? 1.f : 0.f, (float)r.back};
		plan_ways(c, head + 10);
		glPixelStorei(GL_PACK_ALIGNMENT, 1);
		glReadPixels(0, 0, Winsys.resolution.width, Winsys.resolution.height, GL_RGB, GL_UNSIGNED_BYTE, buf.data());
		fwrite(head, 4, 19, eyes); fwrite(buf.data(), 1, buf.size(), eyes); fflush(eyes);
		if (end) break;
		std::string line; if (!std::getline(std::cin, line)) break;
		Act a = {0, false, false, false}; int p = 0, b = 0; std::istringstream(line) >> a.turn >> p >> b; a.paddle = p; a.brake = b;
		press(a); last = a.turn;
	}
	g_game.finish = false;
	r.time = g_game.time; r.dist = best; r.fish = g_game.herring;
	return r;
}

static void say(const Result& r) {
	double pts = r.fish * 10 + Course.GetDimensions().y - r.time * 10;
	printf("{\"finished\":%d,\"why\":\"%s\",\"time\":%.3f,\"fish\":%d,\"dist\":%.1f,\"length\":%.1f,\"points\":%d,\"back\":%d}\n", r.finished, r.why.c_str(), r.time, r.fish, r.dist, r.length, r.finished ? std::max(0, (int)pts) : 0, r.back);
	fflush(stdout);
}

void RunAgent() {
	Trans.LoadTranslations(param.language);
	Course.MakeStandardPolyhedrons();
	Sound.LoadSoundList();
	Char.LoadCharacterList(); Course.LoadObjectTypes(); Course.LoadTerrainTypes(); Env.LoadEnvironmentList(); Course.LoadCourseList();
	Players.LoadAvatars(); Players.LoadPlayers();
	Players.ResetControls(); Players.AllocControl(0); g_game.player = Players.GetPlayer(0); g_game.character = &Char.CharList[0];
	init_ui_snow();
	printf("ready %d %d\n", NPAR, NOBS); fflush(stdout);
	std::string line;
	while (std::getline(std::cin, line)) {
		std::istringstream in(line);
		std::string cmd; in >> cmd;
		if (cmd == "load") {
			std::string group, dir; int light = 0, mirror = 0; in >> group >> dir >> light >> mirror;
			srand(1);
			Course.currentCourseList = &Course.CourseLists[group];
			g_game.course = &(*Course.currentCourseList)[dir];
			g_game.light_id = light; g_game.mirrorred = mirror; g_game.snow_id = g_game.wind_id = 0; g_game.theme_id = g_game.course->music_theme;
			bool ok = Course.LoadCourse(g_game.course);
			map_course();
			g_game.location_id = Course.GetEnv();
			if (getenv("ETR_FILM") || getenv("ETR_EYES")) Env.LoadEnvironment(g_game.location_id, g_game.light_id);
			int all = 0; for (auto& it : Course.NocollArr) all += it.collectable == 1 || it.collectable == 0;
			printf("loaded %d trees %zu fish %d length %.0f\n", ok, Course.CollArr.size(), all, Course.GetPlayDimensions().y); fflush(stdout);
		} else if (cmd == "weights") {
			std::string f; in >> f; std::ifstream i(f, std::ios::binary); i.read((char*)weights.data(), NPAR * 4); printf("ok %ld\n", (long)i.gcount()); fflush(stdout);
		} else if (cmd == "rule") { for (double& x : rule_p) if (!(in >> x)) break; printf("ok\n"); fflush(stdout);
		} else if (cmd == "play") {
			std::string who, out; double shift = 0; in >> who >> shift >> out;
			bool back = getenv("ETR_NOJUMP");
			std::ofstream l; if (!out.empty()) l.open(out);
			say(play(who, weights.data(), shift, false, out.empty() ? nullptr : &l, back ? 60 : 15, back ? 300 : 900, 0, back));
		} else if (cmd == "batch") {                     // many brains on this course: file with n x NPAR floats
			std::string f; int n; double shift = 0, limit = 900, from = 0; in >> f >> n >> shift >> limit >> from;
			std::ifstream i(f, std::ios::binary); std::vector<float> w(NPAR);
			std::string res = "[";
			for (int k = 0; k < n; k++) {
				i.read((char*)w.data(), NPAR * 4);
				Result r = play("net", w.data(), shift, false, nullptr, 25, limit, from, true);
				char b[120]; snprintf(b, 120, "%s[%d,%.2f,%d,%.1f]", k ? "," : "", r.finished, r.time, r.fish, r.dist); res += b;
			}
			printf("%s]\n", res.c_str()); fflush(stdout);
		} else if (cmd == "see") {
			double shift = 0, patience = 8, limit = 300, from = 0; in >> shift >> patience >> limit >> from;
			static FILE* eyes = fopen(getenv("ETR_EYES"), "wb");
			say(see(shift, eyes, patience, limit, from));
		} else if (cmd == "film") {
			std::string who, out, lg; double shift = 0; in >> who >> shift >> out >> lg;
			char c[600]; snprintf(c, 600, "ffmpeg -nostdin -v error -y -f rawvideo -pix_fmt rgb24 -s %dx%d -r 60 -i - -vf vflip,format=yuv420p -c:v libx264 -preset veryfast -crf 14 %s", (int)Winsys.resolution.width, (int)Winsys.resolution.height, out.c_str());
			film_pipe = popen(c, "w"); std::ofstream l; if (!lg.empty()) l.open(lg);
			Result r = play(who, weights.data(), shift, true, lg.empty() ? nullptr : &l); pclose(film_pipe); film_pipe = nullptr; say(r);
		} else if (cmd == "quit") break;
	}
}
