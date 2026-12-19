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
import sciens.cyrodracs.appconfig.TableColumn;
import sciens.cyrodracs.appconfig.ViewNode;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The mount and lens screens of the lens model update, phase A1b (migration
 * V0025; lenses.md L18.19, decision ND2, review gaps 3 and 10): the mount
 * form and list show kind, flange and years; the lens form has a mandatory
 * mount and a mandatory application area, the lenses list an area column.
 */
@SpringBootTest
class MountAndLensScreensTest {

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

    private DataForm form(String code) {
        return store.getAppConfig().getDataForms().get(code);
    }

    private ViewNode view(String code) {
        return Objects.requireNonNull(find(store.getAppConfig().getViewTree().values(), code), code);
    }

    private static ViewNode find(Collection<ViewNode> nodes, String code) {
        for (ViewNode n : nodes) {
            if (code.equals(n.getCode())) return n;
            ViewNode hit = find(n.getChildren(), code);
            if (hit != null) return hit;
        }
        return null;
    }

    private static List<String> headers(ViewNode view) {
        return view.getTableColumns().stream().map(TableColumn::getHeader).toList();
    }

    private static List<String> keys(ViewNode view) {
        return view.getTableColumns().stream().map(TableColumn::getKey).toList();
    }

    private static List<String> names(Enum<?>[] values) {
        return Arrays.stream(values).map(Enum::name).toList();
    }

    private long mountId(String sourceKey) {
        return mounts.findBySourceKey(sourceKey).orElseThrow().getId();
    }

    private long modelId(String sourceKey) {
        return tx.execute(s -> em.createQuery("select m.id from CameraLensModel m where m.sourceKey = :k", Long.class)
                .setParameter("k", sourceKey).getSingleResult());
    }

    // ── the mount form and list ─────────────────────────────────────

    @Test
    void theMountFormShowsKindFlangeAndYears() {
        Map<String, DataFormElement> e = form("cameraLensMount").getElements();
        assertEquals(List.of("name", "producer", "kind", "flangeMm", "threadSize", "defaultFormat", "fromYear", "toYear",
                "note", "generations", "adapters"),
                List.copyOf(e.keySet()), "the generations table since A3a-2 (V0031), thread size, default format, note "
                        + "and adapters since B2 (V0046)");
        assertEquals(DataFormElementType.SELECT, e.get("kind").getType());
        assertTrue(e.get("kind").canWrite());
        assertTrue(e.get("kind").isMandatory(), "the kind is NOT NULL since B2 (MKN, V0045)");
        assertEquals(names(CameraLensMountKind.values()), e.get("kind").getOptions());
        assertEquals(List.of("BAYONET", "THREAD", "BARREL", "SHUTTER", "ATTACHMENT", "FIXED", "UNKNOWN",
                "ADAPTER_SYSTEM"), e.get("kind").getOptions());
        assertEquals(DataFormElementType.INPUT_NUMBER, e.get("flangeMm").getType());
        assertEquals("flangeMm", e.get("flangeMm").bindingPath());
        assertEquals(DataFormElementType.YEAR_PICKER, e.get("fromYear").getType());
        assertEquals("mountFromYearValid", e.get("fromYear").getValidityRule().getExpressionRef());
        assertEquals("mountToYearValid", e.get("toYear").getValidityRule().getExpressionRef());
        assertTrue(store.getIssues().stream().noneMatch(i -> i.toString().contains("cameraLensMount")),
                store.getIssues().toString());
    }

    @Test
    void theMountListShowsKindFlangeAndYears() {
        ViewNode mountsList = view("cameraLensMounts");
        assertEquals(List.of("Name", "Creator", "Kind", "Flange (mm)", "From year", "To year"), headers(mountsList));
        assertEquals(List.of("name", "producer", "kind", "flangeMm", "fromYear", "toYear"), keys(mountsList));
    }

    @Test
    void aKindAndAFlangeAreSavedFromTheMountForm() {
        long m42 = mountId("mount:m42");
        CameraLensMount before = tx.execute(s -> mounts.findById(m42).orElseThrow());
        undo.add(() -> tx.executeWithoutResult(s -> {
            CameraLensMount m = mounts.findById(m42).orElseThrow();
            m.setKind(before.getKind());
            m.setFlangeMm(before.getFlangeMm());
            m.setToYear(before.getToYear());
            m.setThreadSize(before.getThreadSize());
        }));
        assertEquals(CameraLensMountKind.THREAD, before.getKind());
        DataFormData d = new DataFormData();
        d.setDataFormCode("cameraLensMount");
        d.setEntityId(m42);
        d.setValues(new LinkedHashMap<>(Map.of("kind", "BAYONET", "flangeMm", 45.5, "toYear", 1990)));
        saveService.save(d);
        CameraLensMount saved = tx.execute(s -> mounts.findById(m42).orElseThrow());
        assertEquals(CameraLensMountKind.BAYONET, saved.getKind());
        assertEquals(45.5, saved.getFlangeMm());
        assertEquals(1990, saved.getToYear());
        assertEquals("M42", saved.getName(), "fields not sent keep their value");
        assertNull(saved.getThreadSize(), "hidden on a bayonet (mountIsThread, V0046), so saved empty (VR5)");

        Map<String, Object> empty = new HashMap<>();
        empty.put("kind", null);
        d.setValues(empty);
        assertTrue(assertThrows(IllegalArgumentException.class, () -> saveService.save(d)).getMessage()
                .contains("kind"), "the kind can no longer be emptied (MKN, V0045)");
        assertEquals(CameraLensMountKind.BAYONET, tx.execute(s -> mounts.findById(m42).orElseThrow().getKind()));
    }

    // ── the lens form and list ──────────────────────────────────────

    @Test
    void theLensFormHasAMandatoryMountAndApplicationArea() {
        Map<String, DataFormElement> e = form("lensForm").getElements();
        assertEquals(List.of("model", "company", "version", "mount", "generation", "focalKind", "focalFrom", "focalTo",
                "apertureFrom", "apertureTo", "applicationArea", "fromEarliest", "fromLatest", "fromCirca", "toEarliest", "toLatest", "toOngoing", "datingCertainty", "datingReason",
                "mountCertainty", "apertureMechanism", "focusDrive", "stabilised", "oftenSoldAsKit", "shutterOptions", "notes"),
                List.copyOf(e.keySet()), "version and generation since A3a-2 (V0031), company and focal since A3b-2 (V0033), "
                        + "the option table since A4b (V0037), the dating block since B1 (V0043), the facts and notes since B3 (V0052)");
        assertTrue(e.get("mount").isMandatory(), "else a lens without mount slips past the unique index (gap 10)");
        DataFormElement area = e.get("applicationArea");
        assertEquals(DataFormElementType.SELECT, area.getType());
        assertTrue(area.isMandatory(), "ND2");
        assertTrue(area.canWrite());
        assertEquals(names(ApplicationArea.values()), area.getOptions());
        assertEquals(List.of("CAMERA", "ENLARGER", "CINE", "PROJECTION"), area.getOptions());
        assertEquals("lensFromEarliestValid", e.get("fromEarliest").getValidityRule().getExpressionRef(), "B1 (V0043)");
        assertEquals("lensToLatestValid", e.get("toLatest").getValidityRule().getExpressionRef(), "B1 (V0043)");
        assertEquals(DataFormElementType.SELECT, e.get("mountCertainty").getType(), "moved, still a dropdown");
    }

    @Test
    void theLensesListShowsTheApplicationAreaAfterTheMount() {
        assertEquals(List.of("version.model.producer.company.name", "version.model.name", "mount.name",
                "applicationArea", "focalKind", "focalMin", "focalMax", "largestApertureWide", "largestApertureTele",
                "version.model.kind", "version.model.fromEarliest", "version.model.note"), keys(view("lenses")),
                "through the version since A3c-2 (V0035)");
        assertFalse(view("lenses").isAllowAdd(), "no \"+\": a new lens is added in its version's lens table (VS)");
    }

    @Test
    void anAreaIsSavedFromTheLensFormAndAnEmptyMountOrAreaIsRefused() {
        long model = modelId(TWO_MOUNT_MODEL);
        long barrel = mountId("mount:barrel");

        long version = versionOf(model);
        long generation = generationOf(barrel);
        Map<String, Object> noMount = new HashMap<>(Map.of("applicationArea", "ENLARGER",
                "version", version));
        assertTrue(assertThrows(IllegalArgumentException.class, () -> save(noMount)).getMessage()
                .contains("'mount' is mandatory"));
        Map<String, Object> noArea = new HashMap<>(Map.of("mount", barrel, "version", version,
                "generation", generation));
        noArea.put("applicationArea", null);
        assertTrue(assertThrows(IllegalArgumentException.class, () -> save(noArea)).getMessage()
                .contains("'applicationArea' is mandatory"));

        long id = save(new HashMap<>(Map.of("mount", barrel, "applicationArea", "ENLARGER",
                "version", version, "generation", generation)));
        undo.add(() -> tx.executeWithoutResult(s -> lenses.deleteById(id)));
        assertEquals(ApplicationArea.ENLARGER, tx.execute(s -> lenses.findById(id).orElseThrow().getApplicationArea()));

        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        d.setEntityId(id);
        d.setValues(new LinkedHashMap<>(Map.of("applicationArea", "CINE")));
        saveService.save(d);
        assertEquals(ApplicationArea.CINE, tx.execute(s -> lenses.findById(id).orElseThrow().getApplicationArea()));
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

    private long save(Map<String, Object> values) {
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        // focal kind: mandatory on the lens form since A3b-2 (V0033)
        values = new java.util.HashMap<>(values);
        values.putIfAbsent("focalKind", "UNKNOWN");
        d.setValues(values);
        return saveService.save(d).getEntityId();
    }
}
