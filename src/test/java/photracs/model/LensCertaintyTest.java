package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.DataFormData;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.appconfig.DataFormElementType;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * One certainty list on the lens, phase A2a of the lens model update
 * (migration V0026; lenses.md L18.11, L18.12, L18.19; decisions DC, MC, UD,
 * IU, ND2): {@link Certainty} replaces MountCertainty, the field keeps its
 * name {@code mountCertainty}, it is required with default UNKNOWN, and the
 * lens form's dropdown is mandatory.
 */
@SpringBootTest
class LensCertaintyTest {

    private static final String TWO_MOUNT_MODEL = "lens:7artisans-7artisans-10mm-f2.5-af-2026";

    @Autowired AppConfigStore store;
    @Autowired DataFormSaveService saveService;
    @Autowired CameraLensRepository lenses;
    @Autowired CameraLensMountRepository mounts;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private long count(String sql) {
        return tx.execute(s -> ((Number) em.createNativeQuery(sql).getSingleResult()).longValue());
    }

    @Test
    void theMappedCountsMatchTheSpec() {
        // since B3 (V0051) the export's mount certainty (A2a had mapped SURE 10,255, PROBABLE 375, UNKNOWN 666)
        assertEquals(12342, count("select count(*) from camera_lens where mount_certainty = 'SURE'"), "SURE");
        assertEquals(906, count("select count(*) from camera_lens where mount_certainty = 'PROBABLE'"), "PROBABLE");
        assertEquals(0, count("select count(*) from camera_lens where mount_certainty = 'GUESSED'"));
        assertEquals(801, count("select count(*) from camera_lens where mount_certainty = 'UNKNOWN'"),
                "the 666 of A2a (IU) and 135 new lenses on the Unknown mount");
        assertEquals(801, count("select count(*) from camera_lens where mount_certainty = 'UNKNOWN' and mount_id = 53"));
        assertEquals(0, count("select count(*) from camera_lens where mount_certainty is null"));
    }

    @Test
    void theColumnIsRequiredWithDefaultUnknown() {
        List<?> column = tx.execute(s -> em.createNativeQuery(
                "select \"notnull\", dflt_value from pragma_table_info('camera_lens') where name = 'mount_certainty'")
                .getResultList());
        assertEquals(1, column.size());
        Object[] row = (Object[]) column.get(0);
        assertEquals(1, ((Number) row[0]).intValue(), "NOT NULL (ND2)");
        assertEquals("'UNKNOWN'", row[1]);
        assertEquals(Certainty.UNKNOWN, new CameraLens().getMountCertainty(), "a new lens starts UNKNOWN");
    }

    @Test
    void theLensFormHasAMandatoryCertaintyDropdown() {
        DataFormElement e = store.getAppConfig().getDataForms().get("lensForm").getElements().get("mountCertainty");
        assertEquals(DataFormElementType.SELECT, e.getType());
        assertTrue(e.isMandatory(), "ND2");
        assertTrue(e.canWrite());
        assertEquals(Arrays.stream(Certainty.values()).map(Enum::name).toList(), e.getOptions());
        assertEquals(List.of("SURE", "PROBABLE", "GUESSED", "UNKNOWN"), e.getOptions());
    }

    @Test
    void aCertaintyIsSavedAndAnEmptyOneIsRefused() {
        long model = tx.execute(s -> em.createQuery("select m.id from CameraLensModel m where m.sourceKey = :k", Long.class)
                .setParameter("k", TWO_MOUNT_MODEL).getSingleResult());
        long barrel = mounts.findBySourceKey("mount:barrel").orElseThrow().getId();

        Map<String, Object> empty = new HashMap<>(Map.of("mount", barrel, "applicationArea", "ENLARGER",
                "version", versionOf(model), "generation", generationOf(barrel)));
        empty.put("mountCertainty", null);
        assertTrue(assertThrows(IllegalArgumentException.class, () -> save(null, empty)).getMessage()
                .contains("'mountCertainty' is mandatory"));

        long id = save(null, new HashMap<>(Map.of("mount", barrel, "applicationArea", "ENLARGER",
                "mountCertainty", "GUESSED", "version", versionOf(model), "generation", generationOf(barrel))));
        undo.add(() -> tx.executeWithoutResult(s -> lenses.deleteById(id)));
        assertEquals(Certainty.GUESSED, tx.execute(s -> lenses.findById(id).orElseThrow().getMountCertainty()));

        save(id, new LinkedHashMap<>(Map.of("mountCertainty", "SURE")));
        assertEquals(Certainty.SURE, tx.execute(s -> lenses.findById(id).orElseThrow().getMountCertainty()));
    }

    @Test
    void aLensSavedWithoutACertaintyGetsUnknown() {
        long model = tx.execute(s -> em.createQuery("select m.id from CameraLensModel m where m.sourceKey = :k", Long.class)
                .setParameter("k", TWO_MOUNT_MODEL).getSingleResult());
        long barrel = mounts.findBySourceKey("mount:barrel").orElseThrow().getId();
        long id = save(null, new HashMap<>(Map.of("mount", barrel, "applicationArea", "CINE",
                "version", versionOf(model), "generation", generationOf(barrel))));
        undo.add(() -> tx.executeWithoutResult(s -> lenses.deleteById(id)));
        assertEquals(Certainty.UNKNOWN, tx.execute(s -> lenses.findById(id).orElseThrow().getMountCertainty()),
                "the entity default, as for rows added through the model's lens table");
    }

    /** The model's one version (V0030) and the mount's "unknown" generation: required on a lens since A3a-2 (V0031). */
    private long versionOf(long model) {
        return tx.execute(s -> em.createQuery("select v.id from CameraLensVersion v where v.model.id = :m", Long.class)
                .setParameter("m", model).getSingleResult());
    }

    private long generationOf(long mount) {
        return tx.execute(s -> em.createQuery("select g.id from CameraLensMountGeneration g where g.mount.id = :m", Long.class)
                .setParameter("m", mount).getSingleResult());
    }

    private long save(Long id, Map<String, Object> values) {
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        d.setEntityId(id);
        // focal kind: mandatory on the lens form since A3b-2 (V0033)
        if (id == null) values.putIfAbsent("focalKind", "UNKNOWN");
        d.setValues(values);
        return saveService.save(d).getEntityId();
    }
}
