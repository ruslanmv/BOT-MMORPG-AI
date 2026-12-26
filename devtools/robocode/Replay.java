import dev.robocode.tankroyale.client.model.BotState;
import dev.robocode.tankroyale.client.model.BulletState;
import dev.robocode.tankroyale.runner.*;

import java.io.PrintWriter;
import java.nio.file.Path;
import java.util.List;

/**
 * Record ONE new 1-vs-1 battle tick by tick (for a replay video; not a final-test battle: Tank Royale has no seed).
 *   java -cp lib/robocode-tankroyale-runner.jar:. Replay BOT_A BOT_B ROUNDS OUT.jsonl
 * One JSON line per tick: round, turn, bots (name, x, y, body/gun/radar direction, energy), bullets (x, y, owner).
 * The last line is the battle result (same fields as Bench).
 */
public class Replay {
    public static void main(String[] args) throws Exception {
        String a = args[0], b = args[1];
        int rounds = Integer.parseInt(args[2]);
        Path dir = Path.of("bots").toAbsolutePath();
        try (PrintWriter out = new PrintWriter(args[3]);
             BattleRunner runner = BattleRunner.create(x -> x.embeddedServer().suppressServerOutput())) {
            BattleSetup setup = BattleSetup.Companion.oneVsOne(s -> {
                s.setNumberOfRounds(rounds);
                s.setDefaultTurnsPerSecond(-1);
            });
            BattleHandle h = runner.startBattleAsync(setup, List.of(BotEntry.of(dir.resolve(a)), BotEntry.of(dir.resolve(b))));
            int[] turn = {0};
            h.getOnTickEvent().on(out, (java.util.function.Consumer<dev.robocode.tankroyale.client.model.TickEvent>) t -> {
                StringBuilder s = new StringBuilder();
                s.append(String.format("{\"round\": %d, \"turn\": %d, \"bots\": [", t.getRoundNumber(), ++turn[0]));
                boolean first = true;
                for (BotState bs : t.getBotStates()) {
                    if (!first) s.append(", ");
                    first = false;
                    s.append(String.format(java.util.Locale.ROOT,
                        "{\"id\": %d, \"x\": %.1f, \"y\": %.1f, \"dir\": %.1f, \"gun\": %.1f, \"radar\": %.1f, \"energy\": %.1f}",
                        bs.getId(), bs.getX(), bs.getY(), bs.getDirection(), bs.getGunDirection(), bs.getRadarDirection(), bs.getEnergy()));
                }
                s.append("], \"bullets\": [");
                first = true;
                for (BulletState u : t.getBulletStates()) {
                    if (!first) s.append(", ");
                    first = false;
                    s.append(String.format(java.util.Locale.ROOT, "{\"x\": %.1f, \"y\": %.1f, \"owner\": %d}", u.getX(), u.getY(), u.getOwnerId()));
                }
                s.append("]}");
                synchronized (out) { out.println(s); }
            });
            BattleResults res = h.awaitResults();
            int sa = 0, sb = 0, fa = 0, fb = 0, ia = 0, ib = 0;
            for (BotResult r : res.getResults()) {
                if (r.getName().equals(a)) { sa = r.getTotalScore(); fa = r.getFirstPlaces(); ia = r.getId(); }
                if (r.getName().equals(b)) { sb = r.getTotalScore(); fb = r.getFirstPlaces(); ib = r.getId(); }
            }
            synchronized (out) {
                out.printf("{\"result\": true, \"a\": \"%s\", \"b\": \"%s\", \"id_a\": %d, \"id_b\": %d, \"score_a\": %d, \"score_b\": %d, "
                    + "\"rounds_won_a\": %d, \"rounds_won_b\": %d, \"a_won\": %s}%n", a, b, ia, ib, sa, sb, fa, fb, sa > sb);
            }
        }
        System.exit(0);
    }
}
