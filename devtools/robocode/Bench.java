import dev.robocode.tankroyale.runner.*;
import java.nio.file.Path;
import java.util.List;

/**
 * Headless 1-vs-1 Robocode Tank Royale battles with the official runner (embedded server).
 *   java -cp lib/robocode-tankroyale-runner.jar:. Bench BOT_A BOT_B BATTLES ROUNDS
 * Prints one JSON line per battle; the battle winner is the bot with the higher total score.
 */
public class Bench {
    public static void main(String[] args) throws Exception {
        String a = args[0], b = args[1];
        int battles = Integer.parseInt(args[2]), rounds = Integer.parseInt(args[3]);
        Path dir = Path.of("bots").toAbsolutePath();
        try (BattleRunner runner = BattleRunner.create(x -> x.embeddedServer().suppressServerOutput())) {
            for (int i = 1; i <= battles; i++) {
                BattleSetup setup = BattleSetup.Companion.oneVsOne(s -> {
                    s.setNumberOfRounds(rounds);
                    s.setDefaultTurnsPerSecond(-1);  // as fast as possible
                });
                // alternate the order so neither bot always connects first
                List<BotEntry> bots = (i % 2 == 1)
                    ? List.of(BotEntry.of(dir.resolve(a)), BotEntry.of(dir.resolve(b)))
                    : List.of(BotEntry.of(dir.resolve(b)), BotEntry.of(dir.resolve(a)));
                long t0 = System.currentTimeMillis();
                BattleResults res = runner.runBattle(setup, bots);
                int sa = 0, sb = 0, fa = 0, fb = 0;
                for (BotResult r : res.getResults()) {
                    if (r.getName().equals(a)) { sa = r.getTotalScore(); fa = r.getFirstPlaces(); }
                    if (r.getName().equals(b)) { sb = r.getTotalScore(); fb = r.getFirstPlaces(); }
                }
                System.out.printf("{\"battle\": %d, \"a\": \"%s\", \"b\": \"%s\", \"score_a\": %d, \"score_b\": %d, "
                    + "\"rounds_won_a\": %d, \"rounds_won_b\": %d, \"a_won\": %s, \"seconds\": %.1f}%n",
                    i, a, b, sa, sb, fa, fb, sa > sb, (System.currentTimeMillis() - t0) / 1000.0);
            }
        }
        System.exit(0);
    }
}
