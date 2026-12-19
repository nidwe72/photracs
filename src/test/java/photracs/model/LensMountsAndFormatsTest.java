package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.DataForm;
import sciens.cyrodracs.appconfig.DataFormData;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.appconfig.DataFormElementType;
import sciens.cyrodracs.appconfig.ElementState;
import sciens.cyrodracs.appconfig.TableColumn;
import sciens.cyrodracs.appconfig.ParentLink;
import sciens.cyrodracs.appconfig.ViewNode;
import sciens.cyrodracs.appconfig.service.DataFormEvaluationService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.GridDataService;
import sciens.cyrodracs.appconfig.service.ViewDataService;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Real mounts, generations, image formats and adapters (lens model update,
 * phase B2; lenses.md L18.4, L18.6, L18.19 B2; decisions PM, VA, LM, OD, SM,
 * IK, MCK, XM, MKN). V0045 imported {@code image_formats.yaml} and
 * {@code mounts.yaml} of the full export and made the mount kind NOT NULL;
 * V0046 shows the new fields, the adapters table and the image format list.
 */
@SpringBootTest
class LensMountsAndFormatsTest {

    @Autowired AppConfigStore store;
    @Autowired DataFormSaveService saveService;
    @Autowired DataFormEvaluationService evaluation;
    @Autowired GridDataService grids;
    @Autowired ViewDataService views;
    @Autowired CameraLensMountRepository mounts;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private long count(String jpql) {
        return tx.execute(s -> em.createQuery(jpql, Long.class).getSingleResult());
    }

    private CameraLensMount mount(String key) {
        return tx.execute(s -> {
            CameraLensMount m = mounts.findBySourceKey(key).orElseThrow();
            if (m.getDefaultFormat() != null) m.getDefaultFormat().getName();
            if (m.getProducer() != null) m.getProducer().getCompany().getName();
            return m;
        });
    }

    private DataForm form(String code) {
        return store.getAppConfig().getDataForms().get(code);
    }

    private static ViewNode find(Collection<ViewNode> nodes, String code) {
        for (ViewNode n : nodes) {
            if (code.equals(n.getCode())) return n;
            ViewNode hit = find(n.getChildren(), code);
            if (hit != null) return hit;
        }
        return null;
    }

    // ── the data of V0045 ─────────────────────────────────────────

    @Test
    void theExportBroughtTheFujiMountsFormatsAndGenerations() {
        assertEquals(130, count("select count(m) from CameraLensMount m"));
        assertEquals(34, count("select count(f) from ImageFormat f"));
        assertEquals(141, count("select count(g) from CameraLensMountGeneration g"));
        for (String key : List.of("mount:fuji-gx680", "mount:fujica-g690", "mount:fujica-x", "mount:fujifilm-gfx",
                "mount:fujifilm-x")) {
            CameraLensMount m = mount(key);
            assertEquals(CameraLensMountKind.BAYONET, m.getKind(), key);
            assertEquals(1, count("select count(g) from CameraLensMountGeneration g where g.mount.sourceKey = '" + key
                    + "' and g.name = 'unknown'"), key + ": its generation unknown (KN)");
        }
        CameraLensMount x = mount("mount:fujifilm-x");
        assertEquals("Fujifilm X", x.getName());
        assertEquals(17.7, x.getFlangeMm());
        assertEquals(2012, x.getFromYear());
        assertNull(x.getToYear(), "to: ongoing leaves the year empty");
        assertEquals("format:aps-c", x.getDefaultFormat().getSourceKey());
        assertEquals(363, count("select count(l) from CameraLens l where l.mount.sourceKey like 'mount:fuji%'"),
                "the Fuji lenses came in B3 (V0051)");
    }

    @Test
    void theSmallMountsHaveTheirKindAndTheKindIsNotNull() {
        assertEquals(CameraLensMountKind.ADAPTER_SYSTEM, mount("mount:visoflex").getKind());
        assertEquals(CameraLensMountKind.BAYONET, mount("mount:mamiya-c").getKind());
        assertEquals(CameraLensMountKind.FIXED, mount("mount:ricoh-gxr").getKind());
        for (String key : List.of("mount:canon-ex", "mount:contaflex-front", "mount:retina-front")) {
            assertEquals(CameraLensMountKind.ATTACHMENT, mount(key).getKind(), key + ": photracs' kind kept (MK, FG)");
        }
        Object notNull = tx.execute(s -> em.createNativeQuery(
                "select \"notnull\" from pragma_table_info('camera_lens_mount') where name = 'kind'").getSingleResult());
        assertEquals(1, ((Number) notNull).intValue(), "MKN");
        assertEquals(CameraLensMountKind.UNKNOWN, new CameraLensMount().getKind(), "the default, as the column's");
    }

    @Test
    void onlyEmptyValuesWereFilledAndTheRealGenerationsCame() {
        CameraLensMount m42 = mount("mount:m42");
        assertEquals("M42×1", m42.getThreadSize());
        assertEquals("Zeiss Ikon", m42.getProducer().getCompany().getName(), "photracs' producer kept");
        assertEquals(1949, m42.getFromYear());
        assertEquals("format:24x36", m42.getDefaultFormat().getSourceKey());
        assertEquals(1985, mount("mount:minolta-sr").getToYear(), "photracs' year kept where the export has none");
        CameraLensMount leicaR = mount("mount:leica-r");
        assertEquals("Leitz", leicaR.getProducer().getCompany().getName());
        assertEquals(1964, leicaR.getFromYear());
        assertEquals(2009, leicaR.getToYear());
        assertEquals("Voigtländer", mount("mount:dkl").getProducer().getCompany().getName(),
                "a camera-producer role was created for Voigtländer (SF)");
        assertTrue(mount("mount:visoflex").getNote().startsWith("Reflex housing"));
        assertEquals(List.of("1-cam", "2-cam", "3-cam", "R-only", "ROM", "unknown"), tx.execute(s -> em.createQuery(
                "select g.name from CameraLensMountGeneration g where g.mount.sourceKey = 'mount:leica-r' order by g.id",
                String.class).getResultList()).stream().sorted().toList());
        assertEquals(7, count("select count(g) from CameraLensMountGeneration g where g.mount.sourceKey = 'mount:nikon-f'"));
        Integer from = tx.execute(s -> em.createQuery("select g.fromYear from CameraLensMountGeneration g"
                + " where g.sourceKey = 'leica-r#3-cam'", Integer.class).getSingleResult());
        assertEquals(Integer.valueOf(1976), from);
        assertEquals(626, count("select count(l) from CameraLens l where l.generation.name <> 'unknown'"),
                "the lenses stayed on unknown until B3 (V0051)");
        assertEquals(33, count("select count(m) from CameraLensMount m where m.defaultFormat is not null"));
        assertEquals(0, count("select count(m) from CameraLensModel m where m.format is not null or m.imageCircleMm is not null"),
                "the export carries no model format or image circle");
        assertEquals(0, count("select count(a) from CameraLensAdapter a"), "no source has adapter data");
    }

    // ── the screens of V0046 ──────────────────────────────────────

    @Test
    void theMountFormHasThreadSizeDefaultFormatNoteAndAdapters() {
        Map<String, DataFormElement> e = form("cameraLensMount").getElements();
        assertTrue(e.get("kind").isMandatory());
        assertEquals("mountIsThread", e.get("threadSize").getVisibilityRule().getExpressionRef());
        assertEquals(DataFormElementType.ENTITY_SELECT, e.get("defaultFormat").getType());
        assertFalse(e.get("defaultFormat").isMandatory());
        DataFormElement adapters = e.get("adapters");
        assertEquals(DataFormElementType.GRID, adapters.getType());
        assertEquals("system", adapters.getParentReference());
        assertEquals("lensAdapterForm", adapters.getDataFormRef());
        assertEquals("mountIsAdapterSystem", adapters.getVisibilityRule().getExpressionRef());
        assertEquals(List.of("Camera mount", "From", "To", "Note"),
                adapters.getTableColumns().stream().map(TableColumn::getHeader).toList());
        assertEquals(List.of("system", "cameraMount", "fromYear", "toYear", "note"),
                List.copyOf(form("lensAdapterForm").getElements().keySet()));
        assertEquals(List.of("name", "widthMm", "heightMm", "note"),
                List.copyOf(form("imageFormatForm").getElements().keySet()));
        ViewNode list = find(store.getAppConfig().getViewTree().values(), "imageFormats");
        assertNotNull(list);
        assertEquals(34, views.getDataPaged("imageFormats", 0, 10).totalCount());
    }

    @Test
    void threadSizeAndAdaptersAreShownOnlyForTheirKind() {
        long m42 = mount("mount:m42").getId();
        long t2 = mount("mount:t2").getId();
        Map<String, ElementState> thread = evaluation.evaluate("cameraLensMount", m42, null, Map.of());
        assertTrue(thread.get("threadSize").isVisible());
        assertFalse(thread.get("adapters").isVisible());
        Map<String, ElementState> system = evaluation.evaluate("cameraLensMount", t2, null, Map.of());
        assertFalse(system.get("threadSize").isVisible());
        assertTrue(system.get("adapters").isVisible());
        Map<String, ElementState> changed = evaluation.evaluate("cameraLensMount", m42, "kind",
                Map.of("kind", "ADAPTER_SYSTEM"));
        assertTrue(changed.get("adapters").isVisible(), "a change of kind reaches the table");
    }

    @Test
    void anAdapterIsAddedOnTheMountFormAndSavedTwiceIsRefused() {
        long t2 = mount("mount:t2").getId();
        long nikonF = mount("mount:nikon-f").getId();
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensAdapterForm");
        d.setValues(new LinkedHashMap<>(Map.of("cameraMount", nikonF, "fromYear", 1960, "note", "T2 ring for Nikon F")));
        d.setParent(new ParentLink("cameraLensMount", "adapters", t2));
        long id = saveService.save(d).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensAdapter.class, id))));
        tx.executeWithoutResult(s -> {
            CameraLensAdapter a = em.find(CameraLensAdapter.class, id);
            assertEquals(t2, a.getSystem().getId());
            assertEquals(nikonF, a.getCameraMount().getId());
            assertEquals(1960, a.getFromYear());
        });
        assertEquals(1, grids.getGridData("cameraLensMount", "adapters", t2, Map.of(), 0, 50).totalCount());

        DataFormData twice = new DataFormData();
        twice.setDataFormCode("lensAdapterForm");
        twice.setValues(new LinkedHashMap<>(Map.of("cameraMount", nikonF)));
        twice.setParent(new ParentLink("cameraLensMount", "adapters", t2));
        assertThrows(RuntimeException.class, () -> saveService.save(twice));

        DataFormData bad = new DataFormData();
        bad.setDataFormCode("lensAdapterForm");
        bad.setValues(new LinkedHashMap<>(Map.of("cameraMount", mount("mount:pentax-k").getId(), "fromYear", 1980,
                "toYear", 1970)));
        bad.setParent(new ParentLink("cameraLensMount", "adapters", t2));
        String message = assertThrows(RuntimeException.class, () -> saveService.save(bad)).getMessage();
        assertTrue(message.contains("Must not be before fromYear."), message);
    }

    /**
     * LB1 (gridElement.md G9.8.1): editing an adapter onto the key of another
     * (same system and camera mount) is refused by the key check with
     * "Duplicate: …", not by the database. Nothing is changed.
     */
    @Test
    void anAdapterEditedOntoTheKeyOfAnotherIsRefusedAsDuplicate() {
        long t2 = mount("mount:t2").getId();
        long nikonF = mount("mount:nikon-f").getId();
        long pentaxK = mount("mount:pentax-k").getId();
        long first = adapter(t2, nikonF);
        long second = adapter(t2, pentaxK);
        DataFormData edit = new DataFormData();
        edit.setDataFormCode("lensAdapterForm");
        edit.setEntityId(second);
        edit.setValues(new LinkedHashMap<>(Map.of("cameraMount", nikonF)));
        edit.setParent(new ParentLink("cameraLensMount", "adapters", t2));
        IllegalArgumentException e = assertThrows(IllegalArgumentException.class, () -> saveService.save(edit));
        assertTrue(e.getMessage().startsWith("Duplicate: an entry with the same system and cameraMount"), e.getMessage());
        tx.executeWithoutResult(s -> assertEquals(pentaxK,
                em.find(CameraLensAdapter.class, second).getCameraMount().getId()));
        assertTrue(first != second);
    }

    private long adapter(long system, long cameraMount) {
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensAdapterForm");
        d.setValues(new LinkedHashMap<>(Map.of("cameraMount", cameraMount)));
        d.setParent(new ParentLink("cameraLensMount", "adapters", system));
        long id = saveService.save(d).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> {
            CameraLensAdapter a = em.find(CameraLensAdapter.class, id);
            if (a != null) em.remove(a);
        }));
        return id;
    }

    // ── AD: a mount changed away from the adapter-system kind ─────

    /**
     * AD (lenses.md L18.33, the same fix as BG1): a mount of kind
     * ADAPTER_SYSTEM with an adapter row, changed to another kind and saved,
     * still shows its adapters table while it has rows, so the row can be
     * seen and removed. Before the fix the table was hidden and its rows
     * out of reach.
     */
    @Test
    void aMountChangedAwayFromAdapterSystemShowsItsAdaptersUntilTheyAreGone() {
        long t4 = mount("mount:t4").getId();
        long nikonF = mount("mount:nikon-f").getId();
        undo.add(() -> tx.executeWithoutResult(s -> em.find(CameraLensMount.class, t4)
                .setKind(CameraLensMountKind.ADAPTER_SYSTEM)));
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensAdapterForm");
        d.setValues(new LinkedHashMap<>(Map.of("cameraMount", nikonF)));
        d.setParent(new ParentLink("cameraLensMount", "adapters", t4));
        long adapter = saveService.save(d).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> {
            CameraLensAdapter a = em.find(CameraLensAdapter.class, adapter);
            if (a != null) em.remove(a);
        }));

        // the kind changes in the form: the table stays, its row is still there
        assertTrue(evaluation.evaluate("cameraLensMount", t4, "kind", Map.of("kind", "THREAD"))
                .get("adapters").isVisible(), "changing the kind keeps the table with its adapter");
        DataFormData kind = new DataFormData();
        kind.setDataFormCode("cameraLensMount");
        kind.setEntityId(t4);
        kind.setValues(new LinkedHashMap<>(Map.of("kind", "THREAD")));
        saveService.save(kind);
        assertEquals(CameraLensMountKind.THREAD, mount("mount:t4").getKind());
        assertTrue(evaluation.evaluate("cameraLensMount", t4, null, Map.of()).get("adapters").isVisible(),
                "the saved mount of another kind shows its leftover adapter");
        assertEquals(1, grids.getGridData("cameraLensMount", "adapters", t4, Map.of(), 0, 50).totalCount());

        // removing the row hides the table
        grids.deleteGridEntity("cameraLensMount", "adapters", adapter);
        assertFalse(evaluation.evaluate("cameraLensMount", t4, null, Map.of()).get("adapters").isVisible(),
                "no rows and not an adapter system: hidden again");
        // LB5 (gridElement.md G9.8.3): the form evaluates the table itself after the delete
        Map<String, ElementState> afterDelete = evaluation.evaluate("cameraLensMount", t4, "adapters",
                Map.of("kind", "THREAD"));
        assertFalse(afterDelete.get("adapters").isVisible(), "the evaluation after the delete hides the table");
        assertFalse(evaluation.evaluate("cameraLensMount", mount("mount:m42").getId(), null, Map.of())
                .get("adapters").isVisible(), "a thread mount without adapters: hidden");
    }

    @Test
    void theModelFormHasFormatAndImageCircle() {
        Map<String, DataFormElement> e = form("lensModelForm").getElements();
        assertEquals(DataFormElementType.ENTITY_SELECT, e.get("format").getType());
        assertFalse(e.get("format").isMandatory());
        assertEquals(DataFormElementType.INPUT_NUMBER, e.get("imageCircleMm").getType());
    }
}
