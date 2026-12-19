package sciens.cyrodracs.migration;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sciens.cyrodracs.testsupport.TestDatabaseSession;
import sciens.cyrodracs.testsupport.Workspace;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * The test database (a copy of the UI-test snapshot) has every migration
 * script applied, unchanged (framework phase A0b), and the two script folders
 * follow the rules of separation phase S1 (D3, R5-Q1, CQ, L1, L3): V files
 * only in {@code db/migrations}, A files only in {@code db/migrations-app},
 * one number sequence, side marker on every new script, legacy rows under
 * their V names, and the runner {@code tools/apply_migrations.py} reads the
 * same {@code LAST_LEGACY}.
 */
class MigrationsAppliedTest {

    /**
     * The two source folders (separation phase S4c1): framework V scripts in
     * the framework's resources at the repo root, the A scripts in photracs'.
     */
    private static final Map<String, Path> FOLDERS = Map.of(
            "migrations", Workspace.resolve("cyrodracs/src/main/resources/db/migrations"),
            "migrations-app", Workspace.resolve("cyrodracs/photracs/src/main/resources/db/migrations-app"));

    @Test
    void theSnapshotLedgerMatchesTheScripts() throws Exception {
        TestDatabaseSession.prepare();
        try (Connection c = DriverManager.getConnection(System.getProperty("app.default-db.url"))) {
            List<String> problems = MigrationLedger.problems(c);
            assertEquals(List.of(), problems, "apply the scripts to the snapshot: photracs/tools/apply-migrations.sh");
        }
    }

    @Test
    void scriptsAreFoundWithTheirChecksum() {
        var scripts = MigrationLedger.scripts();
        assertFalse(scripts.isEmpty());
        assertEquals("V0000", scripts.get(0).version());
        assertEquals(64, scripts.get(0).sha256().length());
        assertEquals("A0007", scripts.get(7).version());
        assertEquals("V0016", scripts.get(16).version());
    }

    @Test
    void onlyWellFormedNamesCount() {
        assertTrue(MigrationLedger.FILE.matcher("V0012__add_lens_tables.sql").matches());
        assertTrue(MigrationLedger.FILE.matcher("A0013__lenses_data.py").matches());
        assertFalse(MigrationLedger.FILE.matcher("V12__x.sql").matches());
        assertFalse(MigrationLedger.FILE.matcher("V0012_x.sql").matches());
        assertFalse(MigrationLedger.FILE.matcher("B0012__x.sql").matches());
    }

    /** V files only in db/migrations, A files only in db/migrations-app, no number twice (source folders). */
    @Test
    void eachFolderHoldsOnlyItsLetterAndNoNumberRepeats() throws IOException {
        List<String> wrong = new ArrayList<>();
        Set<String> numbers = new TreeSet<>();
        List<String> twice = new ArrayList<>();
        for (String[] folder : new String[][]{{"migrations", "V"}, {"migrations-app", "A"}}) {
            for (Path p : files(FOLDERS.get(folder[0]))) {
                String f = p.getFileName().toString();
                if (!f.matches("[A-Za-z]\\d{4}__.*")) continue;
                if (!MigrationLedger.FILE.matcher(f).matches() || !f.startsWith(folder[1])) wrong.add(folder[0] + "/" + f);
                if (!numbers.add(f.substring(1, 5))) twice.add(f);
            }
        }
        assertEquals(List.of(), wrong, "V scripts belong in db/migrations, A scripts in db/migrations-app");
        assertEquals(List.of(), twice, "a number exists only once across both folders");
    }

    /** Every script above LAST_LEGACY states its side within its first 3 lines, matching its folder. */
    @Test
    void newScriptsStateTheirSide() throws IOException {
        List<String> wrong = new ArrayList<>();
        for (MigrationLedger.Script s : MigrationLedger.scripts().values()) {
            if (s.number() <= MigrationLedger.LAST_LEGACY) continue;
            String side = s.version().startsWith("A") ? "app" : "framework";
            Path p = files(FOLDERS.get(s.folder().substring("db/".length()))).stream()
                    .filter(f -> f.getFileName().toString().startsWith(s.file() + ".")).findFirst().orElseThrow();
            List<String> head = Files.readAllLines(p, StandardCharsets.UTF_8).stream().limit(3).toList();
            boolean ok = head.stream().anyMatch(l -> l.matches("\\s*(--|#)\\s*side:\\s*" + side + "\\s*"));
            if (!ok) wrong.add(s.folder() + "/" + p.getFileName() + " (expected 'side: " + side + "')");
        }
        assertEquals(List.of(), wrong, "side marker within the first 3 lines: '-- side: app' / '# side: framework' …");
    }

    /** The snapshot ledger follows the legacy rule (L1): legacy numbers under V names, new ones under their own. */
    @Test
    void legacyRowsKeepTheirVNames() throws Exception {
        TestDatabaseSession.prepare();
        Set<String> rows = new TreeSet<>();
        try (Connection c = DriverManager.getConnection(System.getProperty("app.default-db.url"));
             Statement st = c.createStatement();
             ResultSet rs = st.executeQuery("SELECT version FROM db_migration")) {
            while (rs.next()) rows.add(rs.getString(1));
        }
        List<String> wrong = new ArrayList<>();
        for (String r : rows) {
            int n = Integer.parseInt(r.substring(1));
            if (r.startsWith("A") && n <= MigrationLedger.LAST_LEGACY) wrong.add("row " + r + " should be V" + r.substring(1));
        }
        for (MigrationLedger.Script s : MigrationLedger.scripts().values()) {
            if (!s.version().startsWith("A")) continue;
            String v = "V" + s.version().substring(1);
            if (s.number() <= MigrationLedger.LAST_LEGACY && !rows.contains(v)) wrong.add(s.file() + " has no row " + v);
            if (s.number() > MigrationLedger.LAST_LEGACY && rows.contains(v)) wrong.add(s.file() + " has a row " + v);
        }
        assertEquals(List.of(), wrong);
    }

    /** The runner reads the same LAST_LEGACY (one source) and finds the snapshot up to date too. */
    @Test
    void theRunnerAgrees() throws Exception {
        assertEquals(String.valueOf(MigrationLedger.LAST_LEGACY), python("--print-last-legacy").strip());
        TestDatabaseSession.prepare();
        String url = System.getProperty("app.default-db.url");
        String out = python("--app-folder", FOLDERS.get("migrations-app").toString(),
                url.substring(url.indexOf(':', "jdbc:".length()) + 1), "--check");
        List<String> lines = out.strip().lines().toList();
        assertEquals("0 pending", lines.get(lines.size() - 1), out);
        assertEquals(MigrationLedger.scripts().size(), lines.stream().filter(l -> l.startsWith("applied")).count(), out);
    }

    /**
     * The wrapper runs from any working directory and takes the A folder as a
     * parameter (separation phase S4c0): from a temp folder with the A folder
     * named explicitly it agrees; with an empty A folder the A ledger rows
     * match no file and it refuses (exit 4). photracs' own wrapper passes its
     * folder (S4c1) and agrees too.
     */
    @Test
    void theRunnerRunsFromAnyFolderWithTheAppFolderAsParameter(@TempDir Path tmp) throws Exception {
        TestDatabaseSession.prepare();
        String url = System.getProperty("app.default-db.url");
        String db = url.substring(url.indexOf(':', "jdbc:".length()) + 1);
        Path wrapper = Workspace.resolve("cyrodracs/tools/apply-migrations.sh");
        Path appFolder = FOLDERS.get("migrations-app");

        Process ok = run(tmp, wrapper.toString(), "--app-folder", appFolder.toString(), db, "--check");
        String out = output(ok);
        assertEquals(0, ok.exitValue(), out);
        assertTrue(out.strip().endsWith("0 pending"), out);

        Process app = run(tmp, Workspace.resolve("cyrodracs/photracs/tools/apply-migrations.sh").toString(), db, "--check");
        String appOut = output(app);
        assertEquals(0, app.exitValue(), appOut);
        assertTrue(appOut.strip().endsWith("0 pending"), appOut);

        Path empty = Files.createDirectories(tmp.resolve("no-app-scripts"));
        Process refused = run(tmp, wrapper.toString(), "--app-folder", empty.toString(), db, "--check");
        String why = output(refused);
        assertEquals(4, refused.exitValue(), why);
        assertTrue(why.contains("ledger rows that match no file"), why);
    }

    private static String python(String... args) throws Exception {
        List<String> cmd = new ArrayList<>(List.of("python3",
                Workspace.resolve("cyrodracs/tools/apply_migrations.py").toString()));
        cmd.addAll(List.of(args));
        Process p = run(null, cmd.toArray(String[]::new));
        String out = output(p);
        assertEquals(0, p.exitValue(), out);
        return out;
    }

    private static Process run(Path dir, String... cmd) throws IOException {
        ProcessBuilder pb = new ProcessBuilder(cmd).redirectErrorStream(true);
        if (dir != null) {
            pb.directory(dir.toFile());
        }
        return pb.start();
    }

    private static String output(Process p) throws Exception {
        String out = new String(p.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        assertTrue(p.waitFor(60, TimeUnit.SECONDS));
        return out;
    }

    private static List<Path> files(Path folder) throws IOException {
        try (Stream<Path> s = Files.list(folder)) {
            return s.sorted().toList();
        }
    }
}
