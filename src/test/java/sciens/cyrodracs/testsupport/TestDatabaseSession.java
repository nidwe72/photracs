package sciens.cyrodracs.testsupport;

import org.junit.platform.launcher.LauncherSession;
import org.junit.platform.launcher.LauncherSessionListener;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.stream.Stream;

/**
 * Gives every test run a fresh copy of the test database (testing.md T6).
 *
 * <p>There is one test database: the UI-test snapshot
 * {@code photracs_tests_ui/snapshot/photracs.db}, found in the workspace
 * like the test configuration (framework phase A0a, decision X6; workspace
 * by {@link Workspace} since separation phase S4c0). Runs once per JUnit launcher session, before any Spring context
 * starts: copies the snapshot into a temporary folder, applies the shared
 * test configuration ({@code photracs_tests_ui/snapshot/test-config.sql},
 * the same file the UI tests use) and points the tests at the copy through
 * system properties. The snapshot is never written. The bootstrap database
 * path points to a file that does not exist yet, so the backend creates it
 * for the copy.
 *
 * <p>System properties {@code test.db.source} and {@code test.config.sql}
 * override the two input files. The temporary folder is deleted when the
 * JVM exits (separation phase S0b).
 */
public class TestDatabaseSession implements LauncherSessionListener {

    static final String DB_URL_PROPERTY = "app.default-db.url";
    static final String BOOTSTRAP_PROPERTY = "app.bootstrap.path";
    private static final String CHECK_LABEL = "test-config rows";

    private static boolean prepared;

    @Override
    public void launcherSessionOpened(LauncherSession session) {
        prepare();
    }

    public static synchronized void prepare() {
        if (prepared) return;
        try {
            Path source = Path.of(System.getProperty("test.db.source", snapshotFile("photracs.db")));
            Path sql = Path.of(System.getProperty("test.config.sql", snapshotFile("test-config.sql")));
            if (!Files.isRegularFile(source)) {
                throw new IllegalStateException("test database not found: " + source);
            }
            if (!Files.isRegularFile(sql)) {
                throw new IllegalStateException("test configuration not found: " + sql);
            }
            Path dir = Files.createTempDirectory("cyrodracs-test-db");
            Runtime.getRuntime().addShutdownHook(new Thread(() -> deleteRecursively(dir)));
            Path copy = dir.resolve("appConfig.db");
            Files.copy(source, copy, StandardCopyOption.REPLACE_EXISTING);
            applySql(copy, Files.readString(sql));
            System.setProperty(DB_URL_PROPERTY, "jdbc:sqlite:" + copy);
            System.setProperty(BOOTSTRAP_PROPERTY, dir.resolve("bootstrap.db").toString());
            prepared = true;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** Deletes the temporary copy and everything in it; best effort at JVM exit. */
    static void deleteRecursively(Path dir) {
        if (!Files.exists(dir)) return;
        try (Stream<Path> paths = Files.walk(dir)) {
            paths.sorted(Comparator.reverseOrder()).forEach(p -> {
                try {
                    Files.deleteIfExists(p);
                } catch (IOException ignored) {
                    // still open or already gone: nothing more to do at shutdown
                }
            });
        } catch (IOException ignored) {
            // folder vanished meanwhile
        }
    }

    /** A file of the UI-test snapshot folder {@code photracs_tests_ui/snapshot} of the workspace. */
    public static String snapshotFile(String file) {
        return Workspace.resolve("photracs_tests_ui/snapshot").resolve(file).toString();
    }

    /** Applies the script statement by statement and checks its row-count line. */
    static void applySql(Path db, String script) {
        try (Connection conn = DriverManager.getConnection("jdbc:sqlite:" + db);
             Statement st = conn.createStatement()) {
            for (String sql : statements(script)) {
                if (sql.regionMatches(true, 0, "SELECT", 0, 6)) {
                    try (ResultSet rs = st.executeQuery(sql)) {
                        if (rs.next() && CHECK_LABEL.equals(rs.getString(1))) {
                            int want = rs.getInt(2);
                            int got = rs.getInt(3);
                            if (want != got) {
                                throw new IllegalStateException("test-config.sql: expected " + want
                                        + " rows, inserted " + got + " (unknown type code?)");
                            }
                        }
                    }
                } else {
                    st.execute(sql);
                }
            }
        } catch (SQLException e) {
            throw new IllegalStateException("test-config.sql failed: " + e.getMessage(), e);
        }
    }

    /** Splits on ';' at line end; drops '--' comment lines. Enough for test-config.sql. */
    static List<String> statements(String script) {
        List<String> result = new ArrayList<>();
        StringBuilder current = new StringBuilder();
        for (String line : script.split("\n")) {
            if (line.strip().startsWith("--")) continue;
            current.append(line).append('\n');
            if (line.strip().endsWith(";")) {
                String sql = current.toString().strip();
                result.add(sql.substring(0, sql.length() - 1));
                current.setLength(0);
            }
        }
        if (!current.toString().isBlank()) result.add(current.toString().strip());
        return result;
    }
}
