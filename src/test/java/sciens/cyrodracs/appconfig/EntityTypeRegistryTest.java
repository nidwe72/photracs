package sciens.cyrodracs.appconfig;

import jakarta.persistence.Table;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The entity-type registry (separation phase S2a1). Until S2c it was checked
 * against the enum DataFormEntityType; since the enum is gone, the names stored
 * in the configuration are checked at load ({@code EntityTypeNameCheckTest}).
 */
@SpringBootTest
class EntityTypeRegistryTest {

    @Autowired EntityTypeRegistry registry;

    @Test
    void registryHoldsTheAppsEntityTypes() {
        List<String> names = registry.names();
        assertEquals(45, names.size(), names.toString());
        assertTrue(names.contains("CAMERA"), names.toString());
        assertTrue(names.contains("SOURCE_KEY_HISTORY"), names.toString());
    }

    @Test
    void namesAreSortedAlphabetically() {
        List<String> names = registry.names();
        assertEquals(names.stream().sorted().toList(), names);
    }

    @Test
    void everyNameMapsToAClassAndBack() {
        for (String name : registry.names()) {
            Class<?> type = registry.classOf(name);
            assertEquals(name, registry.nameOf(type), name);
            assertTrue(registry.isEntityType(type), name);
            assertEquals(name, registry.requireKnown(name));
        }
    }

    @Test
    void derivedNameEqualsTheTableName() {
        for (String name : registry.names()) {
            Table table = registry.classOf(name).getAnnotation(Table.class);
            assertNotNull(table, name + " has no @Table");
            assertEquals(table.name(), name, registry.classOf(name).getName());
        }
    }

    @Test
    void frameworkEntitiesAreNotEntityTypes() {
        assertFalse(registry.contains("APP_CONFIG_OBJECT"));
        assertFalse(registry.contains("USER"));
        assertFalse(registry.contains(null));
        assertThrows(EntityTypeRegistry.UnknownEntityTypeException.class, () -> registry.classOf("NO_SUCH_TYPE"));
        assertThrows(EntityTypeRegistry.UnknownEntityTypeException.class, () -> registry.requireKnown(null));
        assertThrows(IllegalArgumentException.class,
                () -> registry.nameOf(sciens.cyrodracs.appconfig.persistence.AppConfigObjectEntity.class));
    }

    @Test
    void nameRuleSplitsAtCaseAndDigitBoundaries() {
        assertEquals("CAMERA_LENS_MOUNT_2_CAMERA_PRODUCER", EntityTypeRegistry.nameFor("CameraLensMount2CameraProducer"));
        assertEquals("CAMERA", EntityTypeRegistry.nameFor("Camera"));
        assertEquals("SOURCE_KEY_HISTORY", EntityTypeRegistry.nameFor("SourceKeyHistory"));
        assertEquals("A_2_B", EntityTypeRegistry.nameFor("A2B"));
    }
}
