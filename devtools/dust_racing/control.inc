// Local time-trial adapter. The game still owns the car, timing and checkpoints.
#include "../common/targetnodebase.hpp"
#include <cstdio>
#include <cstdlib>

static void drive(Car & car, Race & race, Track & track)
{
    static unsigned tick = 0;
    static int steer = 0, drive = 0;
    if (tick == 0) {
        auto & route = track.trackData().route();
        std::printf("\n@R");
        for (size_t i = 0; i < route.numNodes(); ++i) {
            const auto pt = route.get(i)->location();
            std::printf(" %g %g", double(pt.x()), double(pt.y()));
        }
    }
    if (tick % 2 == 0) {
        std::printf("\n@D %u %.8g %.8g %.8g %d %zu %d %zu\n", tick,
                    double(car.location().i()), double(car.location().j()),
                    double(car.angle()), car.speedInKmh(), race.getCurrentTargetNodeIndex(car),
                    int(car.isOffTrack()), size_t(race.timing().lap(0)));
        std::fflush(stdout);
        if (std::scanf("%d %d", &steer, &drive) != 2) std::_Exit(0);
    }
    ++tick;
    car.setBrakeEnabled(drive < 0);
    car.setAcceleratorEnabled(drive > 0);
    car.steer(steer > 0 ? Car::Steer::Left : steer < 0 ? Car::Steer::Right : Car::Steer::Neutral);
}
