package photracs.guards;

import jakarta.persistence.Column;
import jakarta.persistence.EntityManagerFactory;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import jakarta.persistence.metamodel.EntityType;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import photracs.testsupport.Snapshot;

import javax.sql.DataSource;
import java.lang.reflect.Field;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.TreeSet;

import static org.junit.jupiter.api.Assertions.assertEquals;

/**
 * Schema drift (lenses.md L18.19, phase P1): the database schema comes from
 * the migration scripts, not from Hibernate. photracs' guard of a split
 * class (playground phase D6b, model v5 4.5): its snapshot against its
 * entities; the demo checks its dump against its entities
 * ({@code sciens.cyrodracs.migration.SchemaDriftTest} in {@code cyrodracs_demo}).
 *
 * <p>(a) The tables and columns of the snapshot file equal those of the
 * test copy after Spring has started: a column that
 * {@code ddl-auto=update} added for an entity field means a script is
 * missing. (b) Every index and unique constraint the entities declare
 * ({@code @Index}, {@code @UniqueConstraint}, {@code @Column(unique = true)})
 * exists in the snapshot's {@code sqlite_master} with the same columns.
 * Hibernate does not add unique constraints to existing SQLite tables, and
 * it adds a missing {@code @Index} only to the database it starts on, so
 * (a) alone would not see a missing one.
 */
@SpringBootTest
class SchemaDriftTest {

    /**
     * Declared but not in the databases, on purpose:
     * <ul>
     *   <li>the mapping's unique constraint, checked by
     *       {@code DataFormPersistenceService.checkUniqueConstraints} instead
     *       (lenses.md L18.19 P1, review 10 F3);</li>
     *   <li>{@code uk_camera_lens_key} (phase A3b-1, V0032): the index is on the
     *       generated column {@code focal_key = ifnull(focal_min,-1)} (decision
     *       FK2), the entity names {@code focal_min}, so the columns cannot match
     *       (review 11 F7); {@code LensFocalOnTheLensTest} checks the index.</li>
     * </ul>
     */
    private static final Set<String> ALLOWED_MISSING = Set.of(
            "camera_lens_mount_2_camera_producer unique (camera_lens_mount_id,camera_producer_id)",
            "uk_camera_lens_key");

    @Autowired DataSource dataSource;
    @Autowired EntityManagerFactory emf;

    @Test
    void theTestCopyHasTheTablesAndColumnsOfTheSnapshot() throws Exception {
        Set<String> snapshot;
        try (Connection c = snapshot()) {
            snapshot = columns(c);
        }
        Set<String> started;
        try (Connection c = dataSource.getConnection()) {
            started = columns(c);
        }
        Set<String> added = new TreeSet<>(started);
        added.removeAll(snapshot);
        Set<String> lost = new TreeSet<>(snapshot);
        lost.removeAll(started);
        assertEquals(Set.of(), added, "tables/columns Hibernate added (ddl-auto=update): write a migration script");
        assertEquals(Set.of(), lost, "tables/columns of the snapshot missing in the test copy");
    }

    @Test
    void everyDeclaredIndexExistsInTheDatabase() throws Exception {
        List<String> missing = new ArrayList<>();
        // the snapshot file, not the test copy: Hibernate creates a missing
        // @Index in the copy on start (ddl-auto=update), a script does not
        try (Connection c = snapshot()) {
            Set<String> indexes = indexes(c);
            for (EntityType<?> type : emf.getMetamodel().getEntities()) {
                Class<?> cls = type.getJavaType();
                Table table = cls.getAnnotation(Table.class);
                String name = table != null && !table.name().isEmpty()
                        ? table.name().toLowerCase(Locale.ROOT) : snake(cls.getSimpleName());
                List<String[]> declared = new ArrayList<>();   // {name or "", "unique"|"index", columns}
                if (table != null) {
                    for (Index i : table.indexes()) {
                        declared.add(new String[]{i.name(), i.unique() ? "unique" : "index", columnList(i.columnList())});
                    }
                    for (UniqueConstraint u : table.uniqueConstraints()) {
                        declared.add(new String[]{u.name(), "unique", columnList(String.join(",", u.columnNames()))});
                    }
                }
                for (Field f : cls.getDeclaredFields()) {
                    Column col = f.getAnnotation(Column.class);
                    if (col != null && col.unique()) {
                        declared.add(new String[]{"", "unique", (col.name().isEmpty() ? snake(f.getName()) : col.name())
                                .toLowerCase(Locale.ROOT)});
                    }
                }
                for (String[] d : declared) {
                    String key = name + " " + d[1] + " (" + d[2] + ")";
                    boolean found = indexes.stream().anyMatch(ix -> ix.endsWith("|" + key)
                            && (d[0].isEmpty() || ix.startsWith(d[0].toLowerCase(Locale.ROOT) + "|")));
                    if (!found && !ALLOWED_MISSING.contains(key) && !ALLOWED_MISSING.contains(d[0])) {
                        missing.add((d[0].isEmpty() ? "" : d[0] + ": ") + key);
                    }
                }
            }
        }
        assertEquals(List.of(), missing, "indexes the entities declare but no migration script created");
    }

    /** The snapshot file the test copy was made from, read-only. */
    private static Connection snapshot() throws SQLException {
        return DriverManager.getConnection("jdbc:sqlite:file:"
                + System.getProperty("test.db.source", Snapshot.file("photracs.db")) + "?mode=ro");
    }

    private static String columnList(String list) {
        return Arrays.stream(list.split(","))
                .map(s -> s.trim().split("\\s+")[0].toLowerCase(Locale.ROOT))
                .reduce((a, b) -> a + "," + b).orElse("");
    }

    private static String snake(String camel) {
        return camel.replaceAll("([a-z0-9])([A-Z])", "$1_$2").toLowerCase(Locale.ROOT);
    }

    /** "table.column" of every table. */
    private static Set<String> columns(Connection c) throws SQLException {
        Set<String> out = new TreeSet<>();
        try (ResultSet rs = c.createStatement().executeQuery(
                "SELECT m.name, p.name FROM sqlite_master m, pragma_table_info(m.name) p"
                        + " WHERE m.type = 'table' AND m.name NOT LIKE 'sqlite_%'")) {
            while (rs.next()) out.add(rs.getString(1).toLowerCase(Locale.ROOT) + "." + rs.getString(2).toLowerCase(Locale.ROOT));
        }
        return out;
    }

    /** "index|table unique|index (col,col)" of every index, autoindexes included. */
    private static Set<String> indexes(Connection c) throws SQLException {
        Set<String> out = new TreeSet<>();
        List<String[]> list = new ArrayList<>();
        try (ResultSet rs = c.createStatement().executeQuery(
                "SELECT m.name, l.name, l.\"unique\" FROM sqlite_master m, pragma_index_list(m.name) l"
                        + " WHERE m.type = 'table'")) {
            while (rs.next()) list.add(new String[]{rs.getString(1), rs.getString(2), rs.getString(3)});
        }
        for (String[] ix : list) {
            List<String> cols = new ArrayList<>();
            try (ResultSet rs = c.createStatement().executeQuery(
                    "SELECT name FROM pragma_index_info('" + ix[1].replace("'", "''") + "') ORDER BY seqno")) {
                while (rs.next()) cols.add(String.valueOf(rs.getString(1)).toLowerCase(Locale.ROOT));
            }
            String key = ix[0].toLowerCase(Locale.ROOT) + " " + ("1".equals(ix[2]) ? "unique" : "index")
                    + " (" + String.join(",", cols) + ")";
            out.add(ix[1].toLowerCase(Locale.ROOT) + "|" + key);
        }
        return out;
    }
}
