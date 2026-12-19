package botmmo;

import battlecode.common.*;
import java.util.Random;

/** BOT-MMORPG-AI dev bot for Battlecode 2026 (docs/battlecode-task.md): feed the king, collect
 *  cheese, bite enemies. Local matches only. */
public class RobotPlayer {
    static final Direction[] DIRS = {Direction.NORTH, Direction.NORTHEAST, Direction.EAST, Direction.SOUTHEAST,
        Direction.SOUTH, Direction.SOUTHWEST, Direction.WEST, Direction.NORTHWEST};
    static Random rng;
    static MapLocation king = null;
    static MapLocation explore = null;
    static MapLocation mine = null;
    static final int CARRY_HOME = 20;     // bring cheese home once carrying this much
    static final int START_RATS = 6;      // early pack (half hunt); later rats only from profit
    static final int START_FLOOR = 2200;  // the early pack is built only while this much cheese is left
    static final int MAX_RATS = 10;       // rats built by this king (counted, not sensed)
    static final int MAX_RAT_COST = 40;   // rats get dearer as more are built
    static int built = 0;

    public static void run(RobotController rc) throws GameActionException {
        rng = new Random(rc.getID() * 7919L);
        while (true) {
            try {
                if (rc.getType() == UnitType.RAT_KING) kingTurn(rc); else ratTurn(rc);
            } catch (GameActionException e) {
                // keep playing
            } finally {
                Clock.yield();
            }
        }
    }

    static int myRats(RobotController rc) throws GameActionException {
        int n = 0;
        for (RobotInfo r : rc.senseNearbyRobots(-1, rc.getTeam())) if (r.getType() == UnitType.BABY_RAT) n++;
        return n;
    }

    static void kingTurn(RobotController rc) throws GameActionException {
        // tell every rat where home is (vision is a cone, so new rats may not see the king)
        rc.writeSharedArray(0, rc.getLocation().x + 1);
        rc.writeSharedArray(1, rc.getLocation().y + 1);
        biteNearby(rc);
        int cost = rc.getCurrentRatCost();
        // spend only profit: stay above where we would be with no income at all
        int noIncome = GameConstants.INITIAL_TEAM_CHEESE - GameConstants.RAT_KING_CHEESE_CONSUMPTION * rc.getRoundNum();
        boolean afford = (built < START_RATS && rc.getAllCheese() - cost >= START_FLOOR) || rc.getAllCheese() - cost >= noIncome;
        if (rc.isActionReady() && afford && built < MAX_RATS && cost <= MAX_RAT_COST) {
            for (Direction d : DIRS) {
                MapLocation at = rc.getLocation().add(d).add(d);
                if (rc.canBuildRat(at)) { rc.buildRat(at); built++; break; }
                at = rc.getLocation().add(d);
                if (rc.canBuildRat(at)) { rc.buildRat(at); built++; break; }
            }
        }
        // the king also picks up cheese right next to it
        for (MapInfo m : rc.senseNearbyMapInfos(2)) {
            if (m.getCheeseAmount() > 0 && rc.canPickUpCheese(m.getMapLocation())) { rc.pickUpCheese(m.getMapLocation()); break; }
        }
    }

    static boolean biteNearby(RobotController rc) throws GameActionException {
        RobotInfo best = null;
        for (RobotInfo r : rc.senseNearbyRobots(-1, rc.getTeam().opponent())) {
            if (!rc.canAttack(r.getLocation())) continue;
            if (best == null || r.getType() == UnitType.RAT_KING || r.getHealth() < best.getHealth()) best = r;
        }
        if (best != null) { rc.attack(best.getLocation()); return true; }
        return false;
    }

    static MapLocation[] guesses = null;  // where the enemy king may start (map symmetry)
    static int guess = 0;

    static void ratTurn(RobotController rc) throws GameActionException {
        int kx = rc.readSharedArray(0), ky = rc.readSharedArray(1);
        if (kx > 0 && ky > 0) king = new MapLocation(kx - 1, ky - 1);
        biteNearby(rc);
        // an enemy king in sight: tell everyone (shared array 2,3 = spot, 4 = round) and go for it
        for (RobotInfo r : rc.senseNearbyRobots(-1, rc.getTeam().opponent())) {
            if (r.getType() == UnitType.RAT_KING) {
                rc.writeSharedArray(2, r.getLocation().x + 1);
                rc.writeSharedArray(3, r.getLocation().y + 1);
                rc.writeSharedArray(4, Math.min(rc.getRoundNum() / 2, GameConstants.COMM_ARRAY_MAX_VALUE));
                step(rc, r.getLocation());
                return;
            }
        }
        // hunters (odd IDs): a recent sighting first, else the mirror images of our king's start
        if (rc.getID() % 2 == 1 && king != null) {
            int ex = rc.readSharedArray(2), ey = rc.readSharedArray(3), seen = rc.readSharedArray(4) * 2;
            if (ex > 0 && ey > 0 && rc.getRoundNum() - seen <= 60) { step(rc, new MapLocation(ex - 1, ey - 1)); return; }
            int w = rc.getMapWidth() - 1, h = rc.getMapHeight() - 1;
            if (guesses == null) guesses = new MapLocation[] {
                new MapLocation(w - king.x, h - king.y), new MapLocation(w - king.x, king.y), new MapLocation(king.x, h - king.y)};
            MapLocation g = guesses[guess % 3];
            if (rc.getLocation().distanceSquaredTo(g) <= 8) guess++;
            step(rc, guesses[guess % 3]);
            return;
        }
        if (rc.getRawCheese() >= CARRY_HOME && king != null) {
            if (rc.getLocation().distanceSquaredTo(king) <= GameConstants.CHEESE_TRANSFER_RADIUS_SQUARED
                    && rc.canTransferCheese(king, rc.getRawCheese())) {
                rc.transferCheese(king, rc.getRawCheese());
            } else {
                step(rc, king);
            }
            return;
        }
        MapLocation cheese = null;
        int bestD = Integer.MAX_VALUE;
        for (MapInfo m : rc.senseNearbyMapInfos()) {
            if (m.getCheeseAmount() <= 0) continue;
            int d = rc.getLocation().distanceSquaredTo(m.getMapLocation());
            if (d < bestD) { bestD = d; cheese = m.getMapLocation(); }
        }
        if (cheese != null) {
            if (rc.canPickUpCheese(cheese)) rc.pickUpCheese(cheese); else step(rc, cheese);
            return;
        }
        // remember the nearest cheese mine seen and wait next to it (mines drop 20 cheese at a time)
        for (MapInfo m : rc.senseNearbyMapInfos()) {
            if (m.hasCheeseMine() && (mine == null
                    || rc.getLocation().distanceSquaredTo(m.getMapLocation()) < rc.getLocation().distanceSquaredTo(mine))) {
                mine = m.getMapLocation();
            }
        }
        if (mine != null) {
            if (rc.getLocation().distanceSquaredTo(mine) > 2) step(rc, mine);
            return;
        }
        if (explore == null || rc.getLocation().distanceSquaredTo(explore) <= 4) {
            explore = new MapLocation(rng.nextInt(rc.getMapWidth()), rng.nextInt(rc.getMapHeight()));
        }
        step(rc, explore);
    }

    /** Greedy step toward a target: face it and move forward, else the best free neighbour. */
    static void step(RobotController rc, MapLocation target) throws GameActionException {
        if (!rc.isMovementReady()) return;
        Direction want = rc.getLocation().directionTo(target);
        if (want == Direction.CENTER) return;
        if (rc.getDirection() == want && rc.canMoveForward()) { rc.moveForward(); return; }
        if (rc.getDirection() != want && rc.canTurn(want)) { rc.turn(want); if (rc.canMoveForward()) rc.moveForward(); return; }
        Direction best = null;
        int bestD = Integer.MAX_VALUE;
        for (Direction d : DIRS) {
            if (!rc.canMove(d)) continue;
            int dist = rc.getLocation().add(d).distanceSquaredTo(target);
            if (dist < bestD) { bestD = dist; best = d; }
        }
        if (best != null) { rc.move(best); return; }
        // blocked: dig through dirt in the way if the team can afford it, else pick a new target
        MapLocation ahead = rc.getLocation().add(want);
        int noIncome = GameConstants.INITIAL_TEAM_CHEESE - GameConstants.RAT_KING_CHEESE_CONSUMPTION * rc.getRoundNum();
        if (rc.canRemoveDirt(ahead) && rc.getAllCheese() - GameConstants.DIG_DIRT_CHEESE_COST >= noIncome - 100) {
            rc.removeDirt(ahead);
        } else {
            explore = null;
        }
    }
}
