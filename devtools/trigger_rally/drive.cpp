// SPDX-License-Identifier: GPL-2.0-only
// Headless I/O for Trigger Rally 0.6.6.1. build.py compiles this with PSim.
#include <fstream>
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

static void load_raw(PImage &image, const char *name, int channels) {
    std::ifstream input(name, std::ios::binary);
    input.exceptions(std::ios::badbit | std::ios::failbit);
    image.load(512, 512, channels);
    input.read(reinterpret_cast<char *>(image.getData()), 512 * 512 * channels);
}

PTerrain::PTerrain() {
    // Match the pinned warmup.level dimensions and scales.
    loaded = true;
    tilesize = 16;
    scale_hz = 3.0f;
    scale_vt = 0.1f;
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

int main() {
    std::srand(1);
    PTerrain terrain;
    PVehicleType type;
    if (!type.load("data/cordo.vehicle")) return 2;
    PSim sim;
    sim.setGravity(vec3f(0, 0, -9.81f));
    sim.setTerrain(&terrain);
    // TriggerGame loads the track, advances the empty simulation, then
    // creates the selected car and applies both brakes for the countdown.
    sim.tick(2);
    quatf ori;
    ori.fromZAngle(-RADIANS(180.f));
    PVehicle *car = sim.createVehicle(&type, vec3f(444, -300, 0), ori);
    if (!car) return 3;
    car->ctrl.setZero();
    car->ctrl.brake1 = car->ctrl.brake2 = 1;
    for (int i = 0; i < 750; ++i) sim.tick(0.004f);
    car->ctrl.setZero();

    // Emit initial state, then 25 physics ticks per action.
    std::cout.precision(9);
    for (;;) {
        auto &body = car->getBody();
        auto pos = body.getPosition();
        auto dir = body.getInverseOrientationMatrix().row[1];
        auto vel = body.getLinearVel();
        auto yaw = body.getAngularVel().z;
        std::cout << pos.x << " " << pos.y << " " << pos.z << " " << dir.x << " "
                  << dir.y << " " << vel.x << " " << vel.y << " " << yaw << " "
                  << terrain.getRmapOnRoad(pos) << " " << car->reset_time << std::endl;
        float turn, gas, brake;
        if (!(std::cin >> turn >> gas >> brake)) break;
        if (!(std::abs(turn) <= 1 && gas >= 0 && gas <= 1 && brake >= 0 && brake <= 1))
            return 4;
        car->ctrl.turn.z = turn;
        car->ctrl.throttle = gas;
        car->ctrl.brake1 = brake;
        for (int i = 0; i < 25; ++i) sim.tick(0.004f);
    }
    return 0;
}
