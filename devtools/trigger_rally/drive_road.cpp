// SPDX-License-Identifier: GPL-2.0-only
// Headless I/O for any Trigger Rally 0.6.6.1 road. roads.py compiles this with PSim.
#include <fstream>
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

int main(int argc, char **argv) {
    if (argc != 10) return 5;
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
        if (!(std::abs(turn) <= 1 && gas >= -1 && gas <= 1 && brake >= 0 && brake <= 1))
            return 4;
        car->ctrl.turn.z = turn;
        car->ctrl.throttle = gas;
        car->ctrl.brake1 = brake;
        for (int i = 0; i < ticks; ++i) sim.tick(0.004f);
    }
    return 0;
}
