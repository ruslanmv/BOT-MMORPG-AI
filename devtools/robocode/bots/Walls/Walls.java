import dev.robocode.tankroyale.botapi.*;
import dev.robocode.tankroyale.botapi.events.*;

/** Baseline (written before our bot): drives along the walls with the gun facing inward. */
public class Walls extends Bot {
    public static void main(String[] args) { new Walls().start(); }
    @Override public void run() {
        double max = Math.max(getArenaWidth(), getArenaHeight());
        turnRight(getDirection() % 90);
        forward(max);
        turnGunLeft(90);
        turnLeft(90);
        while (isRunning()) {
            forward(max);
            turnLeft(90);
        }
    }
    @Override public void onScannedBot(ScannedBotEvent e) { fire(2); }
    @Override public void onHitBot(HitBotEvent e) { back(100); }
}
