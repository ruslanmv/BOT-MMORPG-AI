// SPDX-License-Identifier: GPL-3.0-or-later
// Lets a program play SuperTux 0.6.3 without a window, one step at a time.
// build.py adds this to the game's own main.cpp; the game's rules are not changed.
//
// Commands on stdin (text):   L <random seed> <x> <y> <level file>  load a level
//                             A <buttons> <ticks>                  hold buttons for some ticks
//                             S   remember this moment      B   go back to it
// Answer on stdout: FACTS floats, a picture of what is around Tux (ROWS x COLS bytes), and two
// more pictures with the speed of the enemies, sideways and up or down.
// Buttons: 1 left, 2 right, 4 jump, 8 action, 16 down, 32 up. One tick is 1/64 second.
#include <algorithm>
#include <array>
#include <iostream>
#include <map>
#include <queue>
#include <set>
#include <sys/wait.h>
#include <physfs.h>
#include <unistd.h>

#include "badguy/badguy.hpp"
#include "control/codecontroller.hpp"
#include "object/block.hpp"
#include "object/camera.hpp"
#include "object/coin.hpp"
#include "object/music_object.hpp"
#include "object/player.hpp"
#include "object/powerup.hpp"
#include "object/tilemap.hpp"
#include "supertux/constants.hpp"
#include "sprite/sprite.hpp"
#include "supertux/game_session.hpp"
#include "supertux/globals.hpp"
#include "supertux/player_status.hpp"
#include "supertux/sector.hpp"
#include "supertux/tile.hpp"
#include "trigger/door.hpp"
#include "trigger/sequence_trigger.hpp"

namespace agent {

const int FOES = 10, EACH = 9, FACTS = 12 + EACH * FOES;
const int COLS = 24, ROWS = 18, LEFT = 7, ABOVE = 9;  // blocks of 32 pixels around Tux
enum { AIR = 0, SOLID = 1, PLATFORM = 2, HURT = 4, WATER = 8, ENEMY = 16, GOOD = 32, BOX = 64, GOAL = 128 };

// Enemies without a collision_squished() in the game's source: Tux must not jump on them. A human sees the spikes or the fire; the AI gets one bit for it.
bool spiky(const MovingObject* thing) {
  static const std::set<std::string> names = {
    "angrystone", "dart", "darttrap", "fish", "flame", "ghostflame", "ghosttree", "icecrusher",
    "iceflame", "jumpy", "livefire", "livefire_asleep", "livefire_dormant", "mole_rock",
    "plant", "rcrystallo", "spiky", "sspiky", "stalactite", "walking_candle", "willowisp",
    "yeti_stalactite"};
  return names.count(thing->get_class()) > 0;
}

struct Game {
  Savegame& save;
  std::unique_ptr<GameSession> session;
  CodeController pad;
  bool over = false;
  float goal = 0;
  std::vector<float> far;  // blocks still to go to the finish from every place, around walls
  int wide = 0, high = 0;
  std::map<const void*, Vector> was;  // where each enemy was at the last look
  int waited = 1;

  explicit Game(Savegame& s) : save(s) {}

  Sector& sector() { return session->get_current_sector(); }

  void load(const std::string& file, int seed, float x, float y) {
    session.reset();
    save.get_player_status().reset();
    gameRandom.seed(seed);
    g_game_time = 0;
    session.reset(new GameSession(file, save));
    if (session->restart_level() < 0) throw std::runtime_error("no such level " + file);
    if (x > 0) sector().get_player().set_pos(Vector(x, y));
    over = false;
    was.clear();
    for (int c = 0; c < static_cast<int>(Control::CONTROLCOUNT); ++c)
      pad.press(static_cast<Control>(c), false);
    pad.update();
    goal = 0;
    for (const auto& o : sector().get_objects())
      if (auto t = dynamic_cast<SequenceTrigger*>(o.get()))
        goal = std::max(goal, t->get_bbox().get_left());
    if (goal == 0) goal = sector().get_width();
    measure();
  }

  // Only for lessons and scores: the neural player never gets this number.
  void measure() {
    wide = (int)(sector().get_width() / 32);
    high = (int)(sector().get_height() / 32);
    std::vector<float> cost(wide * high, 1.0f);
    for (TileMap* tiles : sector().get_solid_tilemaps()) {
      if (tiles->get_offset().x != 0 || tiles->get_offset().y != 0) continue;
      for (int r = 0; r < std::min(high, tiles->get_height()); ++r)
        for (int k = 0; k < std::min(wide, tiles->get_width()); ++k) {
          const uint32_t a = tiles->get_tile(k, r).get_attributes();
          if ((a & Tile::SOLID) && !(a & (Tile::UNISOLID | Tile::SLOPE))) cost[r * wide + k] = -1;
          else if (a & (Tile::HURTS | Tile::FIRE)) cost[r * wide + k] = std::max(cost[r * wide + k], 15.f);
        }
    }
    far.assign(wide * high, 1e9f);
    typedef std::pair<float, int> Spot;
    std::priority_queue<Spot, std::vector<Spot>, std::greater<Spot>> next;
    for (const auto& o : sector().get_objects())
      if (auto t = dynamic_cast<SequenceTrigger*>(o.get()))
        for (int r = (int)(t->get_bbox().get_top() / 32); r < t->get_bbox().get_bottom() / 32; ++r)
          for (int k = (int)(t->get_bbox().get_left() / 32); k < t->get_bbox().get_right() / 32; ++k)
            if (r >= 0 && k >= 0 && r < high && k < wide && cost[r * wide + k] >= 0) {
              far[r * wide + k] = 0;
              next.push(Spot(0, r * wide + k));
            }
    while (!next.empty()) {
      const Spot s = next.top();
      next.pop();
      if (s.first > far[s.second]) continue;
      const int r = s.second / wide, k = s.second % wide;
      const int step[4][2] = {{0, 1}, {0, -1}, {1, 0}, {-1, 0}};
      for (const auto& d : step) {
        const int a = r + d[0], b = k + d[1];
        if (a < 0 || b < 0 || a >= high || b >= wide || cost[a * wide + b] < 0) continue;
        // this runs from the finish back to Tux: a step down here is a climb for him
        const float there = s.first + cost[a * wide + b] * (d[0] > 0 ? 1.3f : 1.0f);
        if (there < far[a * wide + b]) {
          far[a * wide + b] = there;
          next.push(Spot(there, a * wide + b));
        }
      }
    }
  }

  float to_go(float x, float y) {
    const int k = (int)(x / 32), r = (int)(y / 32);
    float best = 1e9f;
    for (int a = std::max(0, r - 1); a <= std::min(high - 1, r); ++a)
      for (int b = std::max(0, k - 1); b <= std::min(wide - 1, k + 1); ++b)
        if (far[a * wide + b] < 1e8f)
          best = std::min(best, far[a * wide + b] + std::abs(b * 32 + 16 - x) / 32 + std::abs(a * 32 + 16 - y) / 32);
    return best;
  }

  void play(int buttons, int ticks) {
    static const Control keys[] = {Control::LEFT, Control::RIGHT, Control::JUMP,
                                   Control::ACTION, Control::DOWN, Control::UP};
    const float dt = 1.0f / LOGICAL_FPS;
    for (int t = 0; t < ticks && !over; ++t) {
      pad.update();
      for (int k = 0; k < 6; ++k) pad.press(keys[k], buttons >> k & 1);
      sector().get_player().set_controller(&pad);
      g_real_time += dt;
      g_game_time += dt;
      SquirrelVirtualMachine::current()->update(g_game_time);
      session->update(dt, pad);
      Sprite::update_all();  // drawing would do this, see build.py
      Player& tux = sector().get_player();
      over = tux.is_winning() || tux.is_dying() || tux.is_dead();
    }
  }

  std::map<const void*, int> names;  // the same enemy keeps its number

  void mark(unsigned char* map, const Rectf& box, float x0, float y0, int what) {
    int a = std::max(0, (int)std::floor((box.get_left() - x0 + 6) / 32));
    int b = std::min(COLS - 1, (int)std::floor((box.get_right() - x0 - 6) / 32));
    int c = std::max(0, (int)std::floor((box.get_top() - y0 + 6) / 32));
    int d = std::min(ROWS - 1, (int)std::floor((box.get_bottom() - y0 - 6) / 32));
    for (int r = c; r <= d; ++r)
      for (int k = a; k <= b; ++k) map[r * COLS + k] |= what;
  }

  void tell() {
    Player& tux = sector().get_player();
    const Rectf& me = tux.get_bbox();
    const float mx = me.get_left() + me.get_width() / 2, my = me.get_bottom() - 16;
    // the map is fixed to the level's own grid, so blocks do not flicker
    const float x0 = (std::floor(mx / 32) - LEFT) * 32, y0 = (std::floor(my / 32) - ABOVE) * 32;
    unsigned char map[ROWS * COLS] = {0};
    signed char moves[2][ROWS * COLS] = {{0}};  // how fast the enemy in this square moves
    std::map<const void*, Vector> now;
    std::vector<std::array<float, 10>> foes;    // distance, then place, speed, spikes, size, kind, number
    for (TileMap* tiles : sector().get_solid_tilemaps())
      for (int r = 0; r < ROWS; ++r)
        for (int k = 0; k < COLS; ++k) {
          const Vector at = (Vector(x0 + k * 32 + 16, y0 + r * 32 + 16) - tiles->get_offset()) * (1.0f / 32);
          // under the level there is only the fall (the thinking player sees it as danger; older players were taught without)
          static const bool pit = getenv("TUX_PIT") != nullptr;
          if (pit && at.y >= tiles->get_height() && at.x >= 0 && at.x < tiles->get_width()) map[r * COLS + k] |= HURT;
          if (at.x < 0 || at.y < 0 || at.x >= tiles->get_width() || at.y >= tiles->get_height()) continue;
          const uint32_t a = tiles->get_tile((int)at.x, (int)at.y).get_attributes();
          unsigned char& cell = map[r * COLS + k];
          if (a & Tile::SOLID) cell |= a & Tile::UNISOLID ? PLATFORM : pit && (a & Tile::SLOPE) ? SOLID | PLATFORM : SOLID;
          if (a & (Tile::HURTS | Tile::FIRE)) cell |= HURT;
          if (a & Tile::WATER) cell |= WATER;
        }
    for (const auto& o : sector().get_objects()) {
      auto thing = dynamic_cast<MovingObject*>(o.get());
      if (!thing || thing == &tux) continue;
      const Rectf& box = thing->get_bbox();
      if (box.get_right() < x0 || box.get_left() > x0 + COLS * 32) continue;
      if (auto bad = dynamic_cast<BadGuy*>(thing)) {
        if (bad->get_group() == COLGROUP_DISABLED || bad->is_frozen()) continue;
        mark(map, box, x0, y0, spiky(bad) ? ENEMY | HURT : ENEMY);
        const Vector place = box.p1();
        const auto old = was.find(bad);
        Vector go(0, 0);  // pixels each tick
        if (old != was.end()) go = (place - old->second) * (1.0f / waited);
        if (std::abs(go.x) > 20 || std::abs(go.y) > 20) go = Vector(0, 0);
        now[bad] = place;
        for (int axis = 0; axis < 2; ++axis) {
          unsigned char here[ROWS * COLS] = {0};
          mark(here, box, x0, y0, 1);
          const float v = std::max(-7.f, std::min(7.f, axis ? go.y : go.x)) * 16;
          for (int n = 0; n < ROWS * COLS; ++n)
            if (here[n]) moves[axis][n] = (signed char)v;
        }
        float dx = (box.get_left() + box.get_right()) / 2 - mx, dy = (box.get_top() + box.get_bottom()) / 2 - my;
        unsigned kind = 7;
        for (char letter : bad->get_class()) kind = (kind * 1349 + letter) % 65521;  // 1349: no two enemies share a number
        const int number = names.insert({bad, (int)names.size()}).first->second;
        foes.push_back({dx * dx + dy * dy, dx / 32, dy / 32, go.x, go.y, (float)spiky(bad), box.get_width() / 32,
                        box.get_height() / 32, (float)(kind % 256), (float)number});
      } else if (dynamic_cast<Coin*>(thing) || dynamic_cast<PowerUp*>(thing)) mark(map, box, x0, y0, GOOD);
      else if (dynamic_cast<Block*>(thing)) mark(map, box, x0, y0, BOX);
      else if (dynamic_cast<SequenceTrigger*>(thing) || dynamic_cast<Door*>(thing)) mark(map, box, x0, y0, GOAL);
      else if (thing->get_group() == COLGROUP_STATIC || thing->get_group() == COLGROUP_MOVING_STATIC)
        mark(map, box, x0, y0, SOLID);
    }
    const Vector v = tux.get_velocity();
    const float state = tux.is_winning() ? 1.f : tux.is_dying() || tux.is_dead() ? -1.f : 0.f;
    was.swap(now);
    std::sort(foes.begin(), foes.end());
    float facts[FACTS] = {state, mx, me.get_bottom(), v.x, v.y, (float)tux.on_ground(),
                             (float)tux.is_big(), (float)tux.is_swimming(), (mx - x0) / 32 - LEFT,
                             (me.get_bottom() - y0) / 32 - ABOVE, goal, to_go(mx, my)};
    for (int n = 0; n < FOES; ++n)
      for (int k = 0; k < EACH; ++k)
        facts[12 + EACH * n + k] = n < (int)foes.size() ? foes[n][k + 1] : k < 2 ? 20.f : 0.f;
    std::cout.write(reinterpret_cast<const char*>(facts), sizeof facts);
    std::cout.write(reinterpret_cast<const char*>(map), sizeof map);
    std::cout.write(reinterpret_cast<const char*>(moves), sizeof moves);
    std::cout.flush();
  }
};

void run(Savegame& save) {
  Game game(save);
  if (const char* more = getenv("TUX_LEVELS")) PHYSFS_mount(more, nullptr, 1);
  std::string what;
  while (std::cin >> what) {
    if (what == "L") {
      std::string file;
      int seed;
      float x, y;
      std::cin >> seed >> x >> y >> std::ws;
      std::getline(std::cin, file);
      game.load(file, seed, x, y);
      game.play(0, 16);  // Tux lands on the ground
    } else if (what == "A") {
      int buttons, ticks;
      std::cin >> buttons >> ticks;
      game.play(buttons, ticks);
      game.waited = std::max(1, ticks);
    } else if (what == "S") {
      // a copy of the whole program plays on; this one waits here until the copy is done
      const pid_t copy = fork();
      if (copy < 0) return;
      if (copy > 0) {
        int how = 0;
        waitpid(copy, &how, 0);
        if (!WIFEXITED(how) || WEXITSTATUS(how) != 7) _exit(1);
      }
    } else if (what == "R") {  // R <random seed> <x> <y>: other luck, another place to start
      int seed;
      float x, y;
      std::cin >> seed >> x >> y;
      gameRandom.seed(seed);
      game.was.clear();
      game.names.clear();
      if (x > 0) {
        game.sector().get_player().set_pos(Vector(x, y));
        game.sector().get_camera().reset(Vector(x, y));
        game.play(0, 12);
      }
    } else if (what == "B") _exit(7);
    else break;
    game.tell();
  }
  _exit(0);  // nothing to save: no settings, no save game
}

}  // namespace agent
