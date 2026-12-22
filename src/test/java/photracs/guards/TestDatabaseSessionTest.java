package photracs.guards;

import org.junit.jupiter.api.Test;
import photracs.testsupport.Snapshot;
import sciens.cyrodracs.testsupport.TestDatabaseSession;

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
 * playground phase D3; its own tests, the statement splitter among them,
 * live in the framework's module). photracs' guard of a split class
 * (playground phase D6b, model v5 4.5); the demo checks its build from the
 * dump ({@code sciens.cyrodracs.testsupport.TestDatabaseSessionTest} in
 * {@code cyrodracs_demo}).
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
}
