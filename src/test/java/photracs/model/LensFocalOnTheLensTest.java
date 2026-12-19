package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.DataFormData;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Focal and aperture on the lens, lens model update phase A3b-1 (migration
 * V0032; lenses.md L18.19; decisions KF, FK, AN, KN): every lens holds its
 * model's focal kind, focal and largest apertures (mapping of review 9),
 * and the lens key is version, mount, generation, focal and application
 * area (index {@code uk_camera_lens_key} on the generated column
 * {@code focal_key = ifnull(focal_min,-1)}, decision FK2: an empty focal
 * counts as one value). The screens moved to the lens in A3b-2 (V0033); the
 * model's focal fields and texts were dropped in A3c-1 (V0034).
 */
@SpringBootTest
class LensFocalOnTheLensTest {

    /**
     * A model with two lenses on the Unknown mount, CINE and CAMERA, focal 100
     * (both DBs); the CINE lens by its key, as B3 (V0051) split the model's
     * focal list into one lens per focal.
     */
    private static final String TWO_AREA_MODEL = "lens:fernbildlinse-f5-1928";
    private static final String TWO_AREA_CINE_LENS = "lens:fernbildlinse-f5-1928/v1@unknown#unknown~100+cine";
    /** A converter on Pentax K without a focal (focal kind UNKNOWN). */
    private static final String NO_FOCAL_MODEL = "lens:a-rear-converter-1.4x-l-1984";

    private static final String DB_KEY_ERROR = "UNIQUE constraint failed: camera_lens.version_id, camera_lens.mount_id, "
            + "camera_lens.generation_id, camera_lens.focal_key, camera_lens.application_area";

    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;
    @Autowired DataFormSaveService saveService;
    @Autowired CameraLensRepository lenses;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private Object single(String sql) {
        return tx.execute(s -> em.createNativeQuery(sql).getSingleResult());
    }

    private long count(String sql) {
        return ((Number) single(sql)).longValue();
    }

    // ── data (Done when of A3b-1) ─────────────────────────────────

    /**
     * V0032 copied the model's values (review 9 mapping); V0034 (A3c-1) checked
     * that every lens still held them before it dropped the model's seven
     * columns, so the lens values are now the only copy: pinned by count.
     */
    @Test
    void theLensesHoldTheFocalAndAperturesTheModelsHad() {
        // since B3 (V0051) the export's values: 11,296 / 10,407 / 3,614 / 10,781 / 3,569 before
        assertEquals(14049, count("select count(*) from camera_lens"));
        assertEquals(12943, count("select count(*) from camera_lens where focal_min is not null"));
        assertEquals(3958, count("select count(*) from camera_lens where focal_max is not null"));
        assertEquals(13459, count("select count(*) from camera_lens where largest_aperture_wide is not null"));
        assertEquals(3917, count("select count(*) from camera_lens where largest_aperture_tele is not null"));
    }

    /** A3c-1 (V0034; decisions KF, FT): the model has no focal fields and no focal / aperture text. */
    @Test
    void theModelsFocalColumnsAndFieldsAreGone() {
        for (String c : List.of("focal_kind", "focal_min", "focal_max", "aperture_min", "aperture_max", "focal",
                "aperture")) {
            assertEquals(0, count("select count(*) from pragma_table_info('camera_lens_model') where name = '" + c + "'"),
                    c);
        }
        for (java.lang.reflect.Field f : CameraLensModel.class.getDeclaredFields()) {
            assertFalse(f.getName().startsWith("focal") || f.getName().startsWith("aperture"), f.getName());
        }
    }

    @Test
    void theFocalKindsOfTheLensesAreTheFrozenCounts() {
        @SuppressWarnings("unchecked")
        List<Object[]> rows = tx.execute(s -> em.createNativeQuery(
                "select focal_kind, count(*) from camera_lens group by focal_kind order by focal_kind").getResultList());
        Map<String, Long> kinds = new LinkedHashMap<>();
        for (Object[] r : rows) kinds.put(String.valueOf(r[0]), ((Number) r[1]).longValue());
        assertEquals(Map.of("UNIFOCAL", 8985L, "VARIOFOCAL", 3272L, "RANGE", 686L, "UNKNOWN", 1106L), kinds,
                "since B3 (V0051); 6,793 / 2,767 / 847 / 889 before");
    }

    @Test
    void unifocalLensesHaveNoLongEnd() {
        assertEquals(0, count("""
                select count(*) from camera_lens where focal_kind = 'UNIFOCAL'
                and (focal_max is not null or largest_aperture_tele is not null)"""),
                "not copied from the min values");
    }

    @Test
    void aZoomLensReadsItsFocalAndAperturesThroughTheEntity() {
        tx.executeWithoutResult(s -> {
            CameraLens lens = em.createQuery(
                    "select l from CameraLens l where l.version.model.sourceKey = :k", CameraLens.class)
                    .setParameter("k", "lens:contax-tvs-vario-sonnar-28-56mm-f3.5-6.5-1993").getSingleResult();
            assertEquals(FocalKind.VARIOFOCAL, lens.getFocalKind());
            assertEquals(28.0, lens.getFocalMin());
            assertEquals(56.0, lens.getFocalMax());
            assertEquals(3.5, lens.getLargestApertureWide());
            assertEquals(6.5, lens.getLargestApertureTele());
        });
    }

    @Test
    void theLensKeyIsOnTheGeneratedFocalKeyAndTheOldIndexIsGone() {
        assertEquals("CREATE UNIQUE INDEX uk_camera_lens_key ON camera_lens "
                        + "(version_id, mount_id, generation_id, focal_key, application_area)",
                single("select sql from sqlite_master where name = 'uk_camera_lens_key'"));
        assertEquals(0, count("select count(*) from camera_lens where focal_key is not ifnull(focal_min, -1)"),
                "focal_key = ifnull(focal_min,-1), a VIRTUAL generated column (FK2)");
        assertEquals(2L, count("select hidden from pragma_table_xinfo('camera_lens') where name = 'focal_key'"),
                "hidden 2 = VIRTUAL generated");
        assertEquals(0, count("select count(*) from sqlite_master where name = 'uk_camera_lens_model_mount_area'"));
    }

    /**
     * The key columns are NOT NULL in the database, not only in Java (V0038,
     * review finding F2): an empty version or generation would be distinct in
     * {@code uk_camera_lens_key} and let duplicates past it. The table rebuild
     * kept every index.
     */
    @Test
    void theLensKeyColumnsAreNotNullInTheDatabase() {
        for (String c : List.of("version_id", "generation_id", "focal_kind")) {
            assertEquals(1L, count("select \"notnull\" from pragma_table_info('camera_lens') where name = '" + c + "'"),
                    c + " NOT NULL (V0038)");
        }
        assertEquals(5L, count("select count(*) from sqlite_master where type = 'index' and tbl_name = 'camera_lens'"
                + " and name in ('idx_camera_lens_mount', 'uk_camera_lens_source_key', 'idx_camera_lens_version',"
                + " 'idx_camera_lens_generation', 'uk_camera_lens_key')"));
        Long id = ((Number) single("select min(id) from camera_lens")).longValue();
        RuntimeException e = assertThrows(RuntimeException.class, () -> tx.executeWithoutResult(s ->
                em.createNativeQuery("update camera_lens set generation_id = null where id = " + id).executeUpdate()));
        StringBuilder messages = new StringBuilder();
        for (Throwable t = e; t != null; t = t.getCause()) messages.append(t.getMessage()).append(" | ");
        assertTrue(messages.toString().contains("NOT NULL constraint failed: camera_lens.generation_id"),
                messages.toString());
    }

    // ── saving through lensForm ───────────────────────────────────

    private Map<String, Object> keyOf(String modelKey, String area) {
        return keyOf(modelKey, area, null);
    }

    /** The key of the one lens of the model in the area, or of the lens with the given key. */
    private Map<String, Object> keyOf(String modelKey, String area, String lensKey) {
        return tx.execute(s -> {
            CameraLens l = em.createQuery("select l from CameraLens l where l.version.model.sourceKey = :k"
                            + " and l.applicationArea = :a and (:lk is null or l.sourceKey = :lk)", CameraLens.class)
                    .setParameter("k", modelKey).setParameter("a", ApplicationArea.valueOf(area))
                    .setParameter("lk", lensKey).getSingleResult();
            Map<String, Object> v = new HashMap<>();
            v.put("id", l.getId());
            v.put("version", l.getVersion().getId());
            v.put("mount", l.getMount().getId());
            v.put("generation", l.getGeneration().getId());
            v.put("applicationArea", area);
            return v;
        });
    }

    private DataFormData data(Long id, Map<String, Object> values) {
        Map<String, Object> v = new HashMap<>(values);
        v.remove("id");
        // focal kind: mandatory on the lens form since A3b-2 (V0033)
        if (id == null) v.putIfAbsent("focalKind", "UNKNOWN");
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        d.setEntityId(id);
        d.setValues(v);
        return d;
    }

    /**
     * With an empty focal the form's key check is skipped (a value of the
     * constraint is null, {@code allResolved}), so the database index
     * refuses the duplicate and the user gets the raw SQLite error (review 10).
     */
    @Test
    void aDuplicateWithAnEmptyFocalIsRefusedByTheDatabaseIndex() {
        Map<String, Object> key = keyOf(NO_FOCAL_MODEL, "CAMERA");
        long before = lenses.count();
        RuntimeException e = assertThrows(RuntimeException.class, () -> saveService.save(data(null, key)));
        StringBuilder messages = new StringBuilder();
        for (Throwable t = e; t != null; t = t.getCause()) messages.append(t.getMessage()).append(" | ");
        assertTrue(messages.toString().contains(DB_KEY_ERROR), messages.toString());
        assertEquals(before, lenses.count());
    }

    /**
     * Editing a lens onto the key of another (here: with a focal) is refused
     * by the form's key check with "Duplicate: …": the check's count runs
     * without flushing the edited, managed entity (LB1, gridElement.md
     * G9.8.1). Nothing is changed.
     */
    @Test
    void anEditOntoTheKeyOfAnotherLensIsRefused() {
        Map<String, Object> cine = keyOf(TWO_AREA_MODEL, "CINE", TWO_AREA_CINE_LENS);
        Map<String, Object> asCamera = new HashMap<>(cine);
        asCamera.put("applicationArea", "CAMERA");
        IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
                () -> saveService.save(data((Long) cine.get("id"), asCamera)));
        assertTrue(e.getMessage().startsWith("Duplicate: an entry with the same version and mount and generation"
                + " and focalMin and applicationArea"), e.getMessage());
        assertEquals("CINE", single("select application_area from camera_lens where id = " + cine.get("id")));
    }

    /** The same version, mount and generation in another area is another lens. */
    @Test
    void anotherAreaIsAnotherLens() {
        Map<String, Object> key = keyOf(NO_FOCAL_MODEL, "CAMERA");
        key.put("applicationArea", "ENLARGER");
        long id = saveService.save(data(null, key)).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> lenses.deleteById(id)));
        assertEquals("ENLARGER", single("select application_area from camera_lens where id = " + id));
    }
}
