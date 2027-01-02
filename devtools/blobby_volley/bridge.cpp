// SPDX-License-Identifier: GPL-2.0-or-later
// Private headless Blobby Volley 2 protocol. One subprocess per match isolates
// the game's FileSystem singleton, Lua 5.3 rand(), and the opponent's state.
#include <charconv>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>

#include "DuelMatch.h"
#include "FileSystem.h"
#include "ScriptedInputSource.h"

namespace {
unsigned integer(std::string arg) {
    unsigned n;
    auto end = arg.data() + arg.size();
    auto result = std::from_chars(arg.data(), end, n);
    if (result.ec != std::errc{} || result.ptr != end)
        throw std::invalid_argument("invalid unsigned integer");
    return n;
}

// Lua errors are reported by upstream on std::cerr and normally ignored.
// Never emit an observation after an error, even if the game would continue.
struct Diagnostics {
    std::ostringstream errors;
    std::streambuf *original = std::cerr.rdbuf(errors.rdbuf());
    ~Diagnostics() { std::cerr.rdbuf(original); }
    void check() {
        if (errors.tellp() != 0)
            throw std::runtime_error(errors.str());
    }
};

void show(const DuelMatch& m, unsigned tick) {
    const auto lp = m.getBlobPosition(LEFT_PLAYER), lv = m.getBlobVelocity(LEFT_PLAYER);
    const auto rp = m.getBlobPosition(RIGHT_PLAYER), rv = m.getBlobVelocity(RIGHT_PLAYER);
    const auto bp = m.getBallPosition(), bv = m.getBallVelocity();
    std::printf("%u %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g "
                "%d %d %d %d %d %d %d %d %.9g %.9g %.9g\n", tick,
                lp.x, lp.y, lv.x, lv.y, rp.x, rp.y, rv.x, rv.y,
                bp.x, bp.y, bv.x, bv.y, m.getScore(LEFT_PLAYER),
                m.getScore(RIGHT_PLAYER), int(m.getServingPlayer()),
                m.getTouches(LEFT_PLAYER), m.getTouches(RIGHT_PLAYER),
                int(m.getBallActive()), int(m.getBallDown()), int(m.winningPlayer()),
                m.getBallRotation(), m.getBlobState(LEFT_PLAYER), m.getBlobState(RIGHT_PLAYER));
    if (std::fflush(stdout) != 0) throw std::runtime_error("output closed");
}

void run(int argc, char **argv) {
    if (argc != 7)
        throw std::invalid_argument("expected bot side seed target server difficulty");
    const std::string bot = argv[1];
    if (bot != "Union" && bot != "hyp014" && bot != "com_11" &&
        bot != "gintonicV9" && bot != "axji-0-2" && bot != "reduced")
        throw std::invalid_argument("unknown opponent");
    const unsigned side = integer(argv[2]), seed = integer(argv[3]), target = integer(argv[4]);
    const unsigned server = integer(argv[5]), difficulty = integer(argv[6]);
    if (side > 1 || server > 1 || difficulty > 25 ||
        (target != 3 && target != 5 && target != 15))
        throw std::invalid_argument("invalid match settings");

    // Work independently of cwd. No user mods or archives on the search path.
    const auto binary = std::filesystem::canonical("/proc/self/exe");
    FileSystem fs(binary.string());
    fs.addToSearchPath((binary.parent_path() / "engine/data").string());
    std::srand(seed);  // Debian Lua 5.3 math.random(), before loading stock Lua.
    std::cout.setstate(std::ios_base::failbit);  // suppress the rules banner
    Diagnostics diagnostic;
    DuelMatch match(false, "default.lua", target);
    diagnostic.check();
    if (match.getScoreToWin() != int(target))
        throw std::runtime_error("unexpected target");
    auto player = std::make_shared<InputSource>();
    auto opponent = std::make_shared<ScriptedInputSource>(
        "scripts/" + bot, side ? LEFT_PLAYER : RIGHT_PLAYER, difficulty, &match);
    opponent->setSeed(seed);   // native perception/delay RNG, independent of Lua
    opponent->setWaitTime(0);  // skip startup wall-clock delay, no physics changes
    match.setPlayers(PlayerIdentity{}, PlayerIdentity{});
    if (side) match.setInputSources(opponent, player);
    else match.setInputSources(player, opponent);
    match.setServingPlayer(server ? RIGHT_PLAYER : LEFT_PLAYER);
    diagnostic.check();
    unsigned tick = 0;
    show(match, tick);
    std::string line;
    while (match.winningPlayer() == NO_PLAYER && std::getline(std::cin, line)) {
        if (line.size() != 1 || line[0] < '0' || line[0] > '7')
            throw std::invalid_argument("expected one action mask 0..7");
        const int mask = line[0] - '0';
        player->setInput(PlayerInput(mask & 1, mask & 2, mask & 4));
        match.step();
        diagnostic.check();
        show(match, ++tick);
    }
}
} // namespace

int main(int argc, char **argv) {
    try {
        run(argc, argv);
        return 0;
    } catch (const std::exception& ex) {
        std::cerr << "Blobby bridge: " << ex.what() << '\n';
    } catch (...) {
        std::cerr << "Blobby bridge: unhandled native error\n";
    }
    return 1;
}
