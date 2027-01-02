// SPDX-License-Identifier: GPL-2.0-only
// Headless I/O for any Trigger Rally 0.6.6.1 road. roads.py compiles this with PSim.
#include <fstream>
#include <memory>
#include <sstream>
#include <stdexcept>

int PUtil::deblev = 0;
XMLElement *PUtil::loadRootElement(XMLDocument &doc, const std::string &filename,
                                  const char *name) {
    return doc.LoadFile(filename.c_str()) == XML_SUCCESS ? doc.FirstChildElement(name) : nullptr;
}

// No graphics resources are allocated.
PVBuffer::~PVBuffer() = default;
void PTexture::unload() {}
PTerrain::~PTerrain() = default;

// Map size, tile size, scales, start pose and car come from roads.py.
static int map_pixels, map_tile;
static float map_hz, map_vt;

static void load_raw(PImage &image, const char *name, int channels) {
    std::ifstream input(name, std::ios::binary);
    input.exceptions(std::ios::badbit | std::ios::failbit);
    image.load(map_pixels, map_pixels, channels);
    input.read(reinterpret_cast<char *>(image.getData()), map_pixels * map_pixels * channels);
}

static void own_blur(std::vector<std::vector<float>> &filter) {
    std::ifstream input("blur.txt");
    std::vector<std::vector<float>> rows;
    for (std::string line; std::getline(input, line);) {
        std::istringstream row(line);
        std::vector<float> values;
        for (float v; row >> v;) values.push_back(v);
        if (!values.empty()) rows.push_back(values);
    }
    if (!rows.empty()) filter = rows;
}

PTerrain::PTerrain() {
    loaded = true;
    tilesize = map_tile;
    scale_hz = map_hz;
    scale_vt = map_vt;
    scale_hz_inv = 1.0 / scale_hz;
    scale_vt_inv = 1.0 / scale_vt;
    scale_tile_inv = scale_hz_inv / tilesize;
    PImage img, road;
    load_raw(img, "h.raw", 1);
    load_raw(road, "r.raw", 1);
    load_raw(tmap, "t.raw", 3);
    if (!rmap.load(road)) throw std::runtime_error("No road data");
    totsize = img.getcx();
    //LOAD_HEIGHTS
}

// The teacher for practice roads. Before every move it tries about twenty ways to drive
// the next seconds in the same physics and returns the first move of the best one.
// A neural driver never gets this: it has to judge the road by itself.
struct Ahead {
    struct Spot { float x, y, want; };
    struct Car {
        PReferenceFrame at;
        vec3f lin, ang;
        std::vector<PVehiclePart> part;
        v_state_s state;
        PEngineInstance engine;
        v_control_s ctrl;
        float trigger, reset, forward, wheel_ang, wheel, off0, off1, off2;
    };
    struct Move { float turn, gas, brake; };
    struct Gate { int at; float x, y; };
    std::vector<Spot> road;
    std::vector<Gate> gates;
    float base, per, gain, damp, slide, pedal, ease;
    PSim &sim;
    PTerrain &land;
    PVehicle *car;
    int ticks, seconds, index = 0, last = 0;
    size_t gate = 0;
    char dice[128];
    Move best{0, 0, 0};

    Ahead(const char *name, PSim &s, PTerrain &t, PVehicle *c, int k)
        : sim(s), land(t), car(c), ticks(k) {
        std::ifstream in(name);
        in.exceptions(std::ios::badbit | std::ios::failbit);
        int n;
        in >> n >> seconds >> base >> per >> gain >> damp >> slide >> pedal >> ease;
        road.resize(n);
        for (auto &p : road) in >> p.x >> p.y >> p.want;
        in >> n;
        gates.resize(n);
        for (auto &g : gates) in >> g.at >> g.x >> g.y;
        char *real = initstate(1, dice, sizeof dice);  // trying out must not change real luck
        setstate(real);
    }
    Car save() {
        auto &b = car->getBody();
        return {b, b.getLinearVel(), b.getAngularVel(), car->part, car->state, car->iengine,
                car->ctrl, car->reset_trigger_time, car->reset_time, car->forwardspeed,
                car->wheel_angvel, car->wheel_speed, car->offroadtime_begin,
                car->offroadtime_end, car->offroadtime_total};
    }
    void load(const Car &c) {
        auto &b = car->getBody();
        static_cast<PReferenceFrame &>(b) = c.at;
        b.setLinearVel(c.lin);
        b.setAngularVel(c.ang);
        car->part = c.part; car->state = c.state; car->iengine = c.engine; car->ctrl = c.ctrl;
        car->reset_trigger_time = c.trigger; car->reset_time = c.reset;
        car->forwardspeed = c.forward; car->wheel_angvel = c.wheel_ang; car->wheel_speed = c.wheel;
        car->offroadtime_begin = c.off0; car->offroadtime_end = c.off1; car->offroadtime_total = c.off2;
    }
    int follow(int i) {
        auto p = car->getBody().getPosition();
        float near = 1e18f;
        int to = i;
        for (int j = i; j < std::min<int>(i + 25, road.size()); ++j) {
            float d = std::hypot(road[j].x - p.x, road[j].y - p.y);
            if (d < near) near = d, to = j;
        }
        return to;
    }
    Move rule(int i, float pace, float side) {
        auto &b = car->getBody();
        auto p = b.getPosition();
        auto d = b.getInverseOrientationMatrix().row[1];
        auto l = b.getLinearVel();
        const int n = road.size();
        float v = std::hypot(l.x, l.y);
        int j = std::min(n - 1, i + std::max(2, (int)std::lround((base + per * v) / 2)));
        int k = std::max(0, j - 2), m = std::min(n - 1, j + 2);
        float rx = road[m].x - road[k].x, ry = road[m].y - road[k].y, r = std::hypot(rx, ry) + 1e-6f;
        float tx = road[j].x - side * ry / r - p.x, ty = road[j].y + side * rx / r - p.y;
        float angle = std::atan2(d.y * tx - d.x * ty, d.x * tx + d.y * ty);
        float slip = v > 3 ? std::atan2(d.x * l.y - d.y * l.x, d.x * l.x + d.y * l.y) : 0;
        float turn = gain * angle - damp * b.getAngularVel().z + slide * slip;
        float error = pace * road[std::min(n - 1, i + (int)std::lround(v * 0.075f))].want - v;
        float gas = std::max(0.f, std::min(1.f, 0.5f + 0.6f * error) - ease * std::max(0.f, std::abs(slip) - 0.1f));
        return {std::max(-1.f, std::min(1.f, turn)), gas,
                std::max(0.f, std::min(pedal, -0.35f * error - 0.25f))};
    }
    void step(const Move &m) {
        car->ctrl.turn.z = m.turn;
        car->ctrl.throttle = m.gas;
        car->ctrl.brake1 = m.brake;
        for (int i = 0; i < ticks; ++i) sim.tick(0.004f);
    }
    // `shake`: small steering mistakes and a late foot, as a real driver has
    float value(int i, float pace, float side, float shake, Move &first) {
        const int steps = seconds * 250 / ticks, start = i;
        float cost = 0, v = 0;
        size_t g = gate;
        for (int t = 0; t < steps; ++t) {
            Move m = rule(i, pace, side);
            if (!t) first = m;
            m.turn = std::max(-1.f, std::min(1.f, m.turn + ((t / 5) % 2 ? shake : -shake)));
            if (shake != 0 && t % 10 < 2) m.brake = 0;
            step(m);
            i = follow(i);
            auto &b = car->getBody();
            auto p = b.getPosition();
            auto l = b.getLinearVel();
            v = std::hypot(l.x, l.y);
            float away = std::hypot(road[i].x - p.x, road[i].y - p.y);
            float up = b.getInverseOrientationMatrix().row[2].z;
            const float dt = ticks * 0.004f;
            if (g < gates.size()) {
                if (std::hypot(gates[g].x - p.x, gates[g].y - p.y) < 28.f) ++g;
                else if (i > gates[g].at + 14) return 2.f * (i - start) - cost - 300.f;
            }
            if (!land.getRmapOnRoad(p)) cost += 2.5f * dt * std::max(v, 8.f);
            cost += dt * 6.f * std::max(0.f, away - 7.f);
            if (up < 0.35f) return 2.f * (i - start) - cost - 150.f - 20.f * (steps - t) * dt;
            if (i + 1 >= (int)road.size()) return 2.f * (i - start) - cost + 30.f * (steps - t) * dt;
        }
        // the speed it still has is worth something, but not more than the next bend allows
        float want = road[i].want;
        auto &b = car->getBody();
        auto d = b.getInverseOrientationMatrix().row[1];
        auto l = b.getLinearVel();
        float slip = v > 3 ? std::abs(std::atan2(d.x * l.y - d.y * l.x, d.x * l.x + d.y * l.y)) : 0;
        return 2.f * (i - start) - cost + std::min(v, want) - 1.5f * std::max(0.f, v - 1.3f * want)
               - 15.f * std::max(0.f, slip - 0.3f);
    }
    Move think() {
        static const float paces[] = {1.f, 0.75f, 1.35f, 2.f}, sides[] = {0, 3.5f, -3.5f};
        index = follow(index);
        auto p = car->getBody().getPosition();
        if (gate < gates.size() && std::hypot(gates[gate].x - p.x, gates[gate].y - p.y) < 30.f) ++gate;
        const Car now = save();
        char *real = setstate(dice);
        float top = -1e18f;
        int pick = 0, c = 0;
        for (float side : sides)
            for (float pace : paces) {
                Move m, same;
                // a good choice must also survive small mistakes, to either side
                float a = value(index, pace, side, 0.12f, same);
                load(now);
                float b = value(index, pace, side, -0.12f, same);
                load(now);
                m = rule(index, pace, side);
                float got = 0.5f * std::min(a, b) + 0.25f * (a + b) + (c == last ? 3.f : 0.f) + (c ? 0.f : 1.f);
                if (got > top) top = got, pick = c, best = m;
                ++c;
            }
        last = pick;
        setstate(real);
        return best;
    }
};

int main(int argc, char **argv) {
    if (argc != 10 && argc != 11) return 5;
    map_pixels = std::stoi(argv[1]); map_tile = std::stoi(argv[2]);
    map_hz = std::stof(argv[3]); map_vt = std::stof(argv[4]);
    const int ticks = std::stoi(argv[9]);  // 4 ms each, per action
    std::srand(1);
    PTerrain terrain;
    PVehicleType type;
    if (!type.load(argv[8])) return 2;
    PSim sim;
    sim.setGravity(vec3f(0, 0, -9.81f));
    sim.setTerrain(&terrain);
    // TriggerGame loads the track, advances the empty simulation, then
    // creates the selected car and applies both brakes for the countdown.
    sim.tick(2);
    quatf ori;
    ori.fromZAngle(-RADIANS(std::stof(argv[7])));
    PVehicle *car = sim.createVehicle(&type, vec3f(std::stof(argv[5]), std::stof(argv[6]), 0), ori);
    if (!car) return 3;
    car->ctrl.setZero();
    car->ctrl.brake1 = car->ctrl.brake2 = 1;
    for (int i = 0; i < 750; ++i) sim.tick(0.004f);
    car->ctrl.setZero();

    // Emit initial state, then the physics ticks per action.
    std::cout.precision(9);
    std::unique_ptr<Ahead> ahead;
    if (argc == 11) ahead.reset(new Ahead(argv[10], sim, terrain, car, ticks));
    for (;;) {
        auto &body = car->getBody();
        auto pos = body.getPosition();
        auto dir = body.getInverseOrientationMatrix().row[1];
        auto vel = body.getLinearVel();
        auto yaw = body.getAngularVel().z;
        std::cout << pos.x << " " << pos.y << " " << pos.z << " " << dir.x << " "
                  << dir.y << " " << vel.x << " " << vel.y << " " << yaw << " "
                  << terrain.getRmapOnRoad(pos) << " " << car->reset_time;
        // what a driver feels: rising or falling, nose up or down, leaning, tipping over
        auto turning = body.getWorldToLocVector(body.getAngularVel());
        std::cout << " " << vel.z << " " << dir.z << " " << turning.x << " " << turning.y
                  << " " << body.getInverseOrientationMatrix().row[2].z;
        if (ahead) {
            auto m = ahead->think();
            std::cout << " " << m.turn << " " << m.gas << " " << m.brake;
        }
        std::cout << std::endl;
        float turn, gas, brake;
        if (!(std::cin >> turn >> gas >> brake)) break;
        if (!(std::abs(turn) <= 1 && gas >= -1 && gas <= 1 && brake >= 0 && brake <= 1))
            return 4;
        car->ctrl.turn.z = turn;
        car->ctrl.throttle = gas;
        car->ctrl.brake1 = brake;
        for (int i = 0; i < ticks; ++i) sim.tick(0.004f);
    }
    return 0;
}
