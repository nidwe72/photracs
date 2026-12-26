package photracs.guards;

import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import photracs.testsupport.ReleaseGap;
import photracs.testsupport.Snapshot;
import sciens.cyrodracs.migration.MigrationLedger;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;

import static org.junit.jupiter.api.Assertions.assertEquals;

/**
 * The type seeder adds nothing the snapshot does not already have
 * (framework phase A1). The seeder only makes sure the configuration types
 * exist; a new type must also reach both databases as a migration script.
 * Compares the snapshot file (read-only) with the test copy after the
 * backend started, i.e. after the seeder ran. photracs' guard of a split
 * class (playground phase D6b, model v5 4.5); the demo checks its dump
 * ({@code sciens.cyrodracs.migration.SeederTypesMatchSnapshotTest} in
 * {@code cyrodracs_demo}).
 */
@SpringBootTest
class SeederTypesMatchSnapshotTest {

    private static final String TYPES =
            "SELECT t.code, coalesce(p.code, '-'), coalesce(t.field_name, '-'), t.is_collection, t.is_enum,"
                    + " coalesce(t.java_type, '-') FROM app_config_type t"
                    + " LEFT JOIN app_config_type p ON p.id = t.parent_type_id";

    @Autowired
    DataSource dataSource;

    @Test
    void theSeederAddsNoTypeTheSnapshotLacks() throws Exception {
        Set<String> snapshot;
        try (Connection c = DriverManager.getConnection(
                "jdbc:sqlite:file:" + Snapshot.file("photracs.db") + "?mode=ro")) {
            snapshot = types(c);
            // G4 A (T0 WG4): a type of a V script newer than the framework
            // release photracs names reaches the snapshot only with that release.
            List<String> problems = MigrationLedger.problems(c);
            Set<String> gap = problems.stream().allMatch(p -> p.endsWith(" is pending"))
                    ? ReleaseGap.onlyGap(problems) : Set.of();
            Assumptions.assumeTrue(gap.isEmpty(), () -> ReleaseGap.reason(gap));
        }
        Set<String> afterSeeder;
        try (Connection c = dataSource.getConnection()) {
            afterSeeder = types(c);
        }
        Set<String> added = new TreeSet<>(afterSeeder);
        added.removeAll(snapshot);
        assertEquals(Set.of(), added,
                "types the seeder created that the snapshot lacks: write a migration script (dev/howtos.md)");
    }

    private static Set<String> types(Connection c) throws SQLException {
        Set<String> out = new TreeSet<>();
        try (ResultSet rs = c.createStatement().executeQuery(TYPES)) {
            while (rs.next()) {
                out.add(String.join("|", rs.getString(1), rs.getString(2), rs.getString(3),
                        rs.getString(4), rs.getString(5), rs.getString(6)));
            }
        }
        return out;
    }
}
