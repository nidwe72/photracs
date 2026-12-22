package photracs.guards;

import jakarta.persistence.Table;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import sciens.cyrodracs.appconfig.EntityTypeRegistry;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/**
 * photracs' guard of a split class (playground phase D6b, model v5 4.5): the
 * framework's entity-type registry holds the photo app's 45 types, and
 * every table of the model is named like its type, as the registry's name
 * rule derives it from the class name. The registry itself (name rule,
 * mapping both ways, framework entities left out) is tested in the demo
 * ({@code sciens.cyrodracs.appconfig.EntityTypeRegistryTest} in
 * {@code cyrodracs_demo}). Runs in the app's context
 * ({@code photracs.PhotracsApplication}).
 */
@SpringBootTest
class EntityTypeRegistryTest {

    @Autowired EntityTypeRegistry registry;

    @Test
    void registryHoldsTheAppsEntityTypes() {
        List<String> names = registry.names();
        assertEquals(45, names.size(), names.toString());
        assertEquals("photracs.model", registry.modelPackage());
        assertTrue(names.contains("CAMERA"), names.toString());
        assertTrue(names.contains("SOURCE_KEY_HISTORY"), names.toString());
        assertTrue(names.contains("CAMERA_LENS_MOUNT_2_CAMERA_PRODUCER"), names.toString());
    }

    @Test
    void derivedNameEqualsTheTableName() {
        for (String name : registry.names()) {
            Table table = registry.classOf(name).getAnnotation(Table.class);
            assertNotNull(table, name + " has no @Table");
            assertEquals(table.name(), name, registry.classOf(name).getName());
        }
    }
}
