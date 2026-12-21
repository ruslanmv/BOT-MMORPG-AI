import dev.robocode.tankroyale.botapi.*;
import dev.robocode.tankroyale.botapi.events.*;

/** Baseline (written before our bot): circles and fires at whatever it scans. */
public class Spinner extends Bot {
    public static void main(String[] args) { new Spinner().start(); }
    @Override public void run() {
        while (isRunning()) {
            setTurnRate(10); setMaxSpeed(5); setForward(10000); setGunTurnRate(20);
            go();
        }
    }
    @Override public void onScannedBot(ScannedBotEvent e) { fire(3); }
    @Override public void onHitBot(HitBotEvent e) { if (e.isRammed()) setTurnLeft(10); }
}
