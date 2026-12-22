package sciens.cyrodracs.testsupport;

import org.junit.jupiter.api.Test;
import photracs.testsupport.Snapshot;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * The test run works on a fresh copy of the photracs snapshot with the test
 * configuration applied: the app side of the framework's generic
 * {@link TestDatabaseSession} (artifact {@code cyrodracs-test-support} since
 * playground phase D3; its own tests live in the framework's module).
 */
class TestDatabaseSessionTest {

    @Test
    void testsRunOnATemporaryCopyWithTheTestConfiguration() throws Exception {
        String url = System.getProperty(TestDatabaseSession.DB_URL_PROPERTY);
        assertTrue(url != null && url.startsWith("jdbc:sqlite:"), "url: " + url);
        Path copy = Path.of(url.substring("jdbc:sqlite:".length()));
        assertTrue(copy.startsWith(Path.of(System.getProperty("java.io.tmpdir"))), "copy in temp: " + copy);
        assertTrue(Files.exists(copy));
        assertNotEquals(Path.of(Snapshot.file("photracs.db")), copy, "never the snapshot itself");

        try (Connection c = DriverManager.getConnection(url);
             ResultSet rs = c.createStatement().executeQuery(
                     "select count(*) from app_config_object o join app_config_type t on t.id = o.type_id"
                             + " where o.code = 'e2eFields' and t.code = 'DataForm'")) {
            rs.next();
            assertEquals(1, rs.getInt(1), "test form e2eFields present");
        }
    }

    @Test
    void splitsTheScriptIntoStatements() {
        var statements = TestDatabaseSession.statements("""
                -- comment
                DELETE FROM a WHERE id >= 1;
                INSERT INTO a VALUES
                (1, 'x');
                SELECT 'test-config rows', 1, 1;
                """);
        assertEquals(3, statements.size());
        assertEquals("INSERT INTO a VALUES\n(1, 'x')", statements.get(1));
    }
}
