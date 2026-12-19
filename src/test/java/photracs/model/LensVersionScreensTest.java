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
import sciens.cyrodracs.appconfig.ParentLink;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.EntitySelectService;
import sciens.cyrodracs.appconfig.service.GridDataService;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Versions and generations on the screens, lens model update phase A3a-2
 * (migration V0031; lenses.md L18.19, L18.25; decisions UV, UE, VN, IB;
 * mock-up MA3A = A): the model form's versions table before its lens
 * table, the version form, the mount form's generations table, and on the
 * lens form the required selects Version (filtered by the model, with the
 * rule "the version belongs to the lens's model") and Generation
 * (filtered by the mount).
 */
@SpringBootTest
class LensVersionScreensTest {

    private static final String TWO_MOUNT_MODEL = "lens:7artisans-7artisans-10mm-f2.5-af-2026";
    private static final String OTHER_MODEL = "lens:7artisans-7artisans-12mm-f2.8-ii-mf-2022";

    @Autowired AppConfigStore store;
    @Autowired DataFormSaveService saveService;
    @Autowired EntitySelectService selects;
    @Autowired GridDataService grids;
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

    private static List<String> headers(DataFormElement grid) {
        return grid.getTableColumns().stream().map(TableColumn::getHeader).toList();
    }

    private static List<String> keys(DataFormElement grid) {
        return grid.getTableColumns().stream().map(TableColumn::getKey).toList();
    }

    private long modelId(String sourceKey) {
        return tx.execute(s -> em.createQuery("select m.id from CameraLensModel m where m.sourceKey = :k", Long.class)
                .setParameter("k", sourceKey).getSingleResult());
    }

    private long mountId(String sourceKey) {
        return mounts.findBySourceKey(sourceKey).orElseThrow().getId();
    }

    private long versionOf(long model) {
        return tx.execute(s -> em.createQuery("select v.id from CameraLensVersion v where v.model.id = :m", Long.class)
                .setParameter("m", model).getSingleResult());
    }

    private long generationOf(long mount) {
        return tx.execute(s -> em.createQuery("select g.id from CameraLensMountGeneration g where g.mount.id = :m", Long.class)
                .setParameter("m", mount).getSingleResult());
    }

    // ── configuration ─────────────────────────────────────────────

    @Test
    void theModelFormShowsTheVersionsTableBeforeTheLensTable() {
        Map<String, DataFormElement> e = form("lensModelForm").getElements();
        List<String> order = List.copyOf(e.keySet());
        // prices since B5, names and relations between lenses and prices since B7 (V0048), builders since B6 (V0050),
        // constructions since B8 (V0057), lines since B10 (V0062), relationsTo since LB6 (V0066)
        assertEquals(List.of("versions", "lenses", "names", "constructions", "lines", "builders", "relations",
                "relationsTo", "marketPrices"), order.subList(order.size() - 9, order.size()));
        DataFormElement versions = e.get("versions");
        assertEquals(DataFormElementType.GRID, versions.getType());
        assertEquals("model", versions.getParentReference());
        assertEquals("lensVersionForm", versions.getDataFormRef());
        assertEquals(List.of("Name", "From", "To", "Certainty", "Note"), headers(versions));
        assertEquals(List.of("name", "fromEarliest", "toLatest", "datingCertainty", "note"), keys(versions));
        DataFormElement lensTable = e.get("lenses");
        assertEquals(List.of("Version", "Mount", "Generation", "From", "To", "Certainty"), headers(lensTable));
        assertEquals(List.of("version", "mount", "generation", "fromEarliest", "toLatest", "mountCertainty"), keys(lensTable)); // lens dating since B1 (V0043)
        // a read-only overview since A3c-2 (V0035, IL): through version.model, no row form, so no "+"
        assertEquals("version.model", lensTable.getParentReference());
        assertNull(lensTable.getDataFormRef());
        assertEquals("lensesOfModel", lensTable.getEntityProviderRef());
    }

    @Test
    void theVersionFormHasTheLockableModelTheNameTheDatingFieldsAndTheNote() {
        DataForm f = form("lensVersionForm");
        assertEquals("CAMERA_LENS_VERSION", f.getEntity());
        assertEquals(List.of("model", "name", "fromEarliest", "fromLatest", "fromCirca", "toEarliest", "toLatest",
                "toOngoing", "datingCertainty", "datingReason",
                // the version facts and the tables of B3 (V0052, L18.25)
                "weightG", "diameterMm", "lengthMm", "minFocusM", "maxMagnification", "apertureBlades", "roundedBlades",
                "smallestAperture", "apertureScale", "hood", "note", "lenses", "filters", "orderCodes", "pricesNew"),
                List.copyOf(f.getElements().keySet()));
        Map<String, DataFormElement> e = f.getElements();
        assertTrue(e.get("model").isMandatory());
        assertFalse(e.get("name").isMandatory(), "VN: the name is optional");
        assertTrue(e.get("datingCertainty").isMandatory());
        assertEquals(DataFormElementType.TEXTAREA, e.get("note").getType());
        assertEquals("lensVersionToLatestValid", e.get("toLatest").getValidityRule().getExpressionRef());
        // lenses are added and edited here since A3c-2 (V0035, IL, VS)
        DataFormElement lenses = e.get("lenses");
        assertEquals(DataFormElementType.GRID, lenses.getType());
        assertEquals("version", lenses.getParentReference());
        assertEquals("lensForm", lenses.getDataFormRef());
        assertTrue(lenses.isAllowAdd());
        assertEquals(List.of("Mount", "Generation", "Focal from", "Focal to", "From", "To", "Certainty"), headers(lenses));
        assertEquals(List.of("mount", "generation", "focalMin", "focalMax", "fromEarliest", "toLatest", "mountCertainty"), // B1 (V0043)
                keys(lenses));
        assertTrue(store.getIssues().stream().noneMatch(i -> i.toString().contains("lensVersionForm")
                || i.toString().contains("lensModelForm")), store.getIssues().toString());
    }

    @Test
    void theMountFormShowsItsGenerationsAndTheGenerationFormItsFields() {
        DataFormElement g = form("cameraLensMount").getElements().get("generations");
        assertEquals("mount", g.getParentReference());
        assertEquals("lensGenerationForm", g.getDataFormRef());
        assertEquals(List.of("Name", "From", "To", "Note"), headers(g));  // Note since B2 (V0046)
        assertEquals(List.of("mount", "name", "fromYear", "toYear", "note"),
                List.copyOf(form("lensGenerationForm").getElements().keySet()));
        assertEquals("CAMERA_LENS_MOUNT_GENERATION", form("lensGenerationForm").getEntity());
    }

    @Test
    void theLensFormHasRequiredVersionAndGenerationSelects() {
        Map<String, DataFormElement> e = form("lensForm").getElements();
        DataFormElement version = e.get("version");
        assertEquals(DataFormElementType.ENTITY_SELECT, version.getType());
        assertTrue(version.isMandatory(), "IB");
        // A3c-2 (V0035): no model on the lens, so no reload on it and no rule "version of the lens's model"
        assertEquals(List.of(), version.getReloadOnChangeOf());
        assertNull(version.getValidityRule());
        DataFormElement generation = e.get("generation");
        assertTrue(generation.isMandatory(), "IB");
        assertEquals(List.of("mount"), generation.getReloadOnChangeOf());
    }

    @Test
    void theNewConfigurationHasNoIssues() {
        List<String> codes = List.of("lensVersionForm", "lensGenerationForm", "versionsForLens", "generationsForLens",
                "lensVersionCaption", "lensGenerationCaption", "lensVersionFilter", "lensGenerationFilter",
                "lensVersionOfModel", "versions", "generations");
        assertTrue(store.getIssues().stream().noneMatch(i -> codes.stream().anyMatch(c -> i.toString().contains(c))),
                store.getIssues().toString());
    }

    // ── tables and selects ────────────────────────────────────────

    @Test
    void theTablesShowTheVersionOfAModelAndTheGenerationOfAMount() {
        long model = modelId(TWO_MOUNT_MODEL);
        GridDataService.GridPagedResult versions = grids.getGridData("lensModelForm", "versions", model, Map.of(), 0, 50);
        assertEquals(1, versions.totalCount());
        GridDataService.GridPagedResult lensRows = grids.getGridData("lensModelForm", "lenses", model, Map.of(), 0, 50);
        String modelName = tx.execute(s -> em.find(CameraLensModel.class, model).getName());
        assertTrue(lensRows.items().stream().allMatch(r -> modelName.equals(r.get("version"))
                && "unknown".equals(r.get("generation"))), lensRows.items().toString());
        GridDataService.GridPagedResult generations = grids.getGridData("cameraLensMount", "generations",
                mountId("mount:m42"), Map.of(), 0, 50);
        assertEquals(List.of("unknown"), generations.items().stream().map(r -> r.get("name")).toList());
    }

    @Test
    void theVersionCaptionIsTheModelNamePlusTheVersionName() {
        long model = modelId(TWO_MOUNT_MODEL);
        long version = versionOf(model);
        String modelName = tx.execute(s -> em.find(CameraLensModel.class, model).getName());
        assertEquals(modelName, selects.renderOne("versionsForLens", "lensVersionCaption", version).orElseThrow(),
                "VN: an empty name adds nothing");
        tx.executeWithoutResult(s -> em.find(CameraLensVersion.class, version).setName("II"));
        undo.add(() -> tx.executeWithoutResult(s -> em.find(CameraLensVersion.class, version).setName(null)));
        assertEquals(modelName + " · II", selects.renderOne("versionsForLens", "lensVersionCaption", version).orElseThrow());
    }

    @Test
    void theSelectsOfferOnlyTheVersionsOfTheModelAndTheGenerationsOfTheMount() {
        long model = modelId(TWO_MOUNT_MODEL);
        // since A3c-2 (V0035) by the model of the lens's version
        var versions = selects.candidatesFor("lensForm", "version", null,
                Map.of("version", String.valueOf(versionOf(model))), null, null);
        assertEquals(1, versions.getTotalCount());
        assertEquals(String.valueOf(versionOf(model)), String.valueOf(versions.getItems().get(0).getId()));
        assertEquals(0, selects.candidatesFor("lensForm", "version", null, Map.of(), null, null).getTotalCount(),
                "nothing without a version");
        long m42 = mountId("mount:m42");
        var generations = selects.candidatesFor("lensForm", "generation", null, Map.of("mount", String.valueOf(m42)), null, null);
        assertEquals(1, generations.getTotalCount());
        assertEquals("unknown", generations.getItems().get(0).getLabel());
        assertEquals(0, selects.candidatesFor("lensForm", "generation", null, Map.of(), null, null).getTotalCount(),
                "nothing without a mount");
    }

    // ── saving a lens (Done when of A3a-2) ────────────────────────

    private long save(Map<String, Object> values) {
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        // focal kind: mandatory on the lens form since A3b-2 (V0033)
        values = new java.util.HashMap<>(values);
        values.putIfAbsent("focalKind", "UNKNOWN");
        d.setValues(values);
        return saveService.save(d).getEntityId();
    }

    @Test
    void aNewLensNeedsAVersionAndAGenerationOfItsMount() {
        long model = modelId(TWO_MOUNT_MODEL);
        long barrel = mountId("mount:barrel");
        long version = versionOf(model);
        long generation = generationOf(barrel);
        Map<String, Object> base = Map.of("mount", barrel, "applicationArea", "CINE");

        Map<String, Object> noVersion = new HashMap<>(base);
        noVersion.put("generation", generation);
        assertTrue(assertThrows(IllegalArgumentException.class, () -> save(noVersion)).getMessage()
                .contains("'version' is mandatory"));
        Map<String, Object> noGeneration = new HashMap<>(base);
        noGeneration.put("version", version);
        assertTrue(assertThrows(IllegalArgumentException.class, () -> save(noGeneration)).getMessage()
                .contains("'generation' is mandatory"));

        Map<String, Object> otherGeneration = new HashMap<>(base);
        otherGeneration.put("version", version);
        otherGeneration.put("generation", generationOf(mountId("mount:m42")));
        assertThrows(RuntimeException.class, () -> save(otherGeneration), "the generation of another mount");

        Map<String, Object> ok = new HashMap<>(base);
        ok.put("version", version);
        ok.put("generation", generation);
        long id = save(ok);
        undo.add(() -> tx.executeWithoutResult(s -> lenses.deleteById(id)));
        tx.executeWithoutResult(s -> {
            CameraLens lens = lenses.findById(id).orElseThrow();
            assertEquals(version, lens.getVersion().getId());
            assertEquals(generation, lens.getGeneration().getId());
        });
    }

    @Test
    void theModelsLensTableIsAReadOnlyOverviewThroughTheVersion() {
        // A3c-2 (V0035, IL): rows by version.model; a dotted reference without "+" is accepted (G9.6)
        long model = modelId(TWO_MOUNT_MODEL);
        assertEquals(3, grids.getGridData("lensModelForm", "lenses", model, Map.of(), 0, 50).totalCount());
        assertEquals(3, grids.getGridData("lensVersionForm", "lenses", versionOf(model), Map.of(), 0, 50).totalCount());
        assertTrue(store.getIssues().stream().noneMatch(i -> i.code().startsWith("PARENT_REFERENCE")),
                store.getIssues().toString());
    }

    @Test
    void aVersionIsAddedInTheModelsVersionsTable() {
        long model = modelId(TWO_MOUNT_MODEL);
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensVersionForm");
        d.setValues(new LinkedHashMap<>(Map.of("name", "II", "fromEarliest", 2026, "datingCertainty", "GUESSED",
                "note", "test version")));
        d.setParent(new ParentLink("lensModelForm", "versions", model));
        long id = saveService.save(d).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensVersion.class, id))));
        tx.executeWithoutResult(s -> {
            CameraLensVersion v = em.find(CameraLensVersion.class, id);
            assertEquals(model, v.getModel().getId());
            assertEquals(Certainty.GUESSED, v.getDatingCertainty());
        });
        assertEquals(2, grids.getGridData("lensModelForm", "versions", model, Map.of(), 0, 50).totalCount());

        DataFormData bad = new DataFormData();
        bad.setDataFormCode("lensVersionForm");
        bad.setValues(new LinkedHashMap<>(Map.of("fromEarliest", 1990, "fromLatest", 1980, "datingCertainty", "GUESSED")));
        bad.setParent(new ParentLink("lensModelForm", "versions", model));
        String message = assertThrows(RuntimeException.class, () -> saveService.save(bad)).getMessage();
        assertTrue(message.contains("Must not be before fromEarliest."), message);
    }
}
