import dev.robocode.tankroyale.botapi.*;
import dev.robocode.tankroyale.botapi.events.*;
import java.util.Random;

/** Ours (docs/robocode-task.md): radar lock, linear-aim gun, orbiting movement. */
public class Hunter extends Bot {
    public static void main(String[] args) { new Hunter().start(); }

    final Random rng = new Random();
    int moveDir = 1;
    double lastEnemyEnergy = 100;
    int lastScanTurn = -100;
    double lastEnemyHeading = Double.NaN;

    @Override public void run() {
        setAdjustGunForBodyTurn(true);
        setAdjustRadarForGunTurn(true);
        setAdjustRadarForBodyTurn(true);
        while (isRunning()) {
            if (getTurnNumber() - lastScanTurn > 2) setTurnRadarLeft(360);  // lost it: sweep
            go();
        }
    }

    @Override public void onScannedBot(ScannedBotEvent e) {
        lastScanTurn = getTurnNumber();
        double ex = e.getX(), ey = e.getY();
        double dist = Math.hypot(ex - getX(), ey - getY());

        // radar: overshoot past the enemy so the lock holds
        double rb = radarBearingTo(ex, ey);
        setTurnRadarLeft(rb + Math.signum(rb == 0 ? 1 : rb) * 20);

        // gun: linear prediction of where the enemy will be when the bullet arrives
        double power = dist < 150 ? 3 : dist < 400 ? 2 : 1.2;
        power = Math.min(power, Math.max(0.1, getEnergy() / 4));
        double speed = calcBulletSpeed(power);
        // circular prediction: keep the enemy's last turn rate and speed (a straight-line
        // prediction missed a bot circling on the spot every time)
        double head = e.getDirection();
        double dHead = Double.isNaN(lastEnemyHeading) ? 0 : normalizeRelativeAngle(head - lastEnemyHeading);
        lastEnemyHeading = head;
        double px = ex, py = ey, h = head;
        for (int t = 1; t < 100; t++) {
            h += dHead;
            px += Math.cos(Math.toRadians(h)) * e.getSpeed();
            py += Math.sin(Math.toRadians(h)) * e.getSpeed();
            if (Math.hypot(px - getX(), py - getY()) <= speed * t) break;
        }
        px = Math.max(18, Math.min(getArenaWidth() - 18, px));
        py = Math.max(18, Math.min(getArenaHeight() - 18, py));
        double gb = gunBearingTo(px, py);
        setTurnGunLeft(gb);
        if (getGunHeat() == 0 && Math.abs(gb) < 4 && getEnergy() > 0.5) setFire(power);

        // movement: orbit at ~90 degrees to the enemy, closing in when far, backing off when near
        double drop = lastEnemyEnergy - e.getEnergy();
        lastEnemyEnergy = e.getEnergy();
        if (drop >= 0.1 && drop <= 3.0 && rng.nextDouble() < 0.6) moveDir = -moveDir;  // it fired
        double offset = dist > 400 ? 60 : dist < 200 ? 120 : 90;
        // wall smoothing: turn the planned heading step by step until a point 120 px ahead is
        // inside the arena (never flip back and forth every turn, which froze v1 in place)
        double absBearing = getDirection() + bearingTo(ex, ey);
        double heading = absBearing + offset * moveDir;
        for (int k = 0; k < 36 && !inField(heading, 120); k++) heading += 10 * moveDir;
        // driving backwards is fine: pick the body turn that is shortest either way
        double turn = normalizeRelativeAngle(heading - getDirection());
        double fwd = 150;
        if (Math.abs(turn) > 90) { turn = normalizeRelativeAngle(turn - 180); fwd = -150; }
        setTurnLeft(turn);
        setForward(fwd);
        setMaxSpeed(8);
    }

    boolean inField(double headingDeg, double dist) {
        double r = Math.toRadians(headingDeg), m = 40;
        double x = getX() + Math.cos(r) * dist, y = getY() + Math.sin(r) * dist;
        return x > m && y > m && x < getArenaWidth() - m && y < getArenaHeight() - m;
    }

    // The same bot object plays every round and the turn number restarts at each round:
    // reset what we remember, or the radar never sweeps again from round 2 on (v1-v3 bug).
    @Override public void onRoundStarted(RoundStartedEvent e) {
        lastScanTurn = -100;
        lastEnemyEnergy = 100;
        lastEnemyHeading = Double.NaN;
        moveDir = 1;
    }

    @Override public void onHitWall(HitWallEvent e) { moveDir = -moveDir; }
    @Override public void onHitBot(HitBotEvent e) { moveDir = -moveDir; }
}
