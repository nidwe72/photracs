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
import sciens.cyrodracs.appconfig.ParentLink;
import sciens.cyrodracs.appconfig.TableColumn;
import sciens.cyrodracs.appconfig.service.DataFormEvaluationService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.EntitySelectService;
import sciens.cyrodracs.appconfig.service.GridDataService;
import sciens.cyrodracs.appconfig.service.ViewDataService;
import sciens.cyrodracs.expression.ExpressionContext;
import sciens.cyrodracs.expression.ExpressionResolver;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Shutter screens, lens model update phase A4b (migration V0037; lenses.md
 * L18.8, L18.19; decisions SH, US, SR, USP): the option table on the lens
 * form, shown only for a lens on a mount of kind SHUTTER (visibility snippet
 * lensHasShutterMount on mount.kind), the option form, the Shutters list in
 * the group "Mounts and shutters" with its sizes table, and the
 * shutter-producer role on the company form. Real rows of the snapshot:
 * lens 535 on the mount "Shutter (leaf shutter)" ({@code mount:shutter})
 * with its one option to the size "unknown" of the shutter "unknown"
 * (V0036), lens 193 on M42. Saved records are deleted again.
 */
@SpringBootTest
class LensShutterScreensTest {

    private static final long SHUTTER_LENS = 535L;
    private static final long M42_LENS = 193L;

    @Autowired AppConfigStore store;
    @Autowired ExpressionResolver expressions;
    @Autowired DataFormEvaluationService evaluation;
    @Autowired DataFormSaveService saveService;
    @Autowired EntitySelectService selects;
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

    private DataForm form(String code) {
        return store.getAppConfig().getDataForms().get(code);
    }

    private static List<String> headers(DataFormElement grid) {
        return grid.getTableColumns().stream().map(TableColumn::getHeader).toList();
    }

    private static List<String> keys(DataFormElement grid) {
        return grid.getTableColumns().stream().map(TableColumn::getKey).toList();
    }

    private long unknownSize() {
        return tx.execute(s -> em.createQuery("select z.id from CameraLensShutterSize z where z.sourceKey = :k", Long.class)
                .setParameter("k", "shutter:unknown:unknown").getSingleResult());
    }

    private long unknownCompany() {
        return tx.execute(s -> em.createQuery("select c.id from PhotoEquipmentCompany c where c.sourceKey = :k", Long.class)
                .setParameter("k", "maker:unknown").getSingleResult());
    }

    // ── configuration ─────────────────────────────────────────────

    @Test
    void theOptionTableShownByTheMountKindComesBeforeTheNotes() {
        Map<String, DataFormElement> e = form("lensForm").getElements();
        List<String> order = List.copyOf(e.keySet());
        assertEquals("shutterOptions", order.get(order.size() - 2), "before the lens notes of B3 (V0052)");
        DataFormElement options = e.get("shutterOptions");
        assertEquals(DataFormElementType.GRID, options.getType());
        assertEquals("lens", options.getParentReference());
        assertEquals("lensShutterOptionForm", options.getDataFormRef());
        assertEquals(List.of("Shutter", "Size", "From", "To", "Certainty"), headers(options));
        assertEquals(List.of("size.shutter.name", "size.size", "fromYear", "toYear", "certainty"), keys(options));
        assertEquals("lensHasShutterMount", options.getVisibilityRule().getExpressionRef());
        assertEquals(List.of("mount"), List.copyOf(options.getReloadOnChangeOf()));
    }

    @Test
    void theOptionFormHasTheLockableLensTheSizeTheYearsAndTheCertainty() {
        DataForm f = form("lensShutterOptionForm");
        assertEquals("CAMERA_LENS_SHUTTER_OPTION", f.getEntity());
        assertEquals(List.of("lens", "size", "fromYear", "toYear", "certainty"), List.copyOf(f.getElements().keySet()));
        Map<String, DataFormElement> e = f.getElements();
        assertTrue(e.get("lens").isMandatory());
        assertTrue(e.get("size").isMandatory());
        assertTrue(e.get("certainty").isMandatory());
        assertEquals(DataFormElementType.SELECT, e.get("certainty").getType());
        assertEquals(List.of("SURE", "PROBABLE", "GUESSED", "UNKNOWN"), e.get("certainty").getOptions());
        assertEquals("shutterOptionToYearValid", e.get("toYear").getValidityRule().getExpressionRef());
    }

    @Test
    void theShuttersListSitsInMountsAndShuttersAndItsFormHasTheSizesTable() {
        var group = store.getAppConfig().getViewTree().values().stream().filter(v -> "grpMounts".equals(v.getCode()))
                .findFirst().orElseThrow();
        assertEquals(List.of("cameraLensMounts", "lensMountMappings", "lensShutters", "imageFormats"),
                group.getChildren().stream().map(v -> v.getCode()).toList());
        DataForm f = form("lensShutterForm");
        assertEquals("CAMERA_LENS_SHUTTER", f.getEntity());
        assertEquals(List.of("producer", "name", "fromYear", "toYear", "sizes"), List.copyOf(f.getElements().keySet()));
        assertTrue(f.getElements().get("producer").isMandatory(), "USP: a shutter always has its producer");
        DataFormElement sizes = f.getElements().get("sizes");
        assertEquals("shutter", sizes.getParentReference());
        assertEquals("lensShutterSizeForm", sizes.getDataFormRef());
        assertEquals(List.of("Size", "Cell thread"), headers(sizes));
        assertEquals(List.of("shutter", "size", "cellThread"),
                List.copyOf(form("lensShutterSizeForm").getElements().keySet()));
    }

    @Test
    void theCompanyFormHasTheShutterProducerRole() {
        Map<String, DataFormElement> e = form("companyForm").getElements();
        // note, relations, relationsTo and brandOwnerships since B6 (V0050)
        assertEquals(List.of("name", "fullName", "foundedYear", "closedYear", "note", "names", "cameraRoles", "lensRoles",
                "shutterRoles", "relations", "relationsTo", "brandOwnerships"), List.copyOf(e.keySet()));
        DataFormElement roles = e.get("shutterRoles");
        assertEquals("company", roles.getParentReference());
        assertEquals("shutterProducerForm", roles.getDataFormRef());
        assertEquals(List.of("Shutters from", "To"), headers(roles));
        assertEquals(List.of("company", "fromYear", "toYear"),
                List.copyOf(form("shutterProducerForm").getElements().keySet()));
    }

    @Test
    void theNewConfigurationHasNoIssues() {
        List<String> codes = List.of("lensShutterOptionForm", "lensShutterForm", "lensShutterSizeForm",
                "shutterProducerForm", "lensShutters", "allLensShutters", "allShutterSizes", "allShutterProducers",
                "shutterRolesOfCompany", "lensShutterCaption", "shutterSizeCaption", "shutterProducerCaption",
                "lensHasShutterMount", "shutterOptions", "shutterRoles");
        assertTrue(store.getIssues().stream().noneMatch(i -> codes.stream().anyMatch(c -> i.toString().contains(c))),
                store.getIssues().toString());
    }

    // ── the visibility rule ───────────────────────────────────────

    @Test
    void theOptionTableIsShownOnlyForALensOnAShutterMount() {
        assertTrue(evaluation.evaluate("lensForm", SHUTTER_LENS, null, Map.of()).get("shutterOptions").isVisible());
        assertFalse(evaluation.evaluate("lensForm", M42_LENS, null, Map.of()).get("shutterOptions").isVisible());

        // a change of mount reaches the table (reload on mount)
        long shutter = mounts.findBySourceKey("mount:shutter").orElseThrow().getId();
        long m42 = mounts.findBySourceKey("mount:m42").orElseThrow().getId();
        Map<String, ElementState> toShutter = evaluation.evaluate("lensForm", null, "mount",
                Map.of("mount", String.valueOf(shutter)));
        assertTrue(toShutter.get("shutterOptions").isVisible());
        Map<String, ElementState> toM42 = evaluation.evaluate("lensForm", SHUTTER_LENS, "mount",
                Map.of("mount", String.valueOf(m42)));
        assertTrue(toM42.get("shutterOptions").isVisible(), "BG1: its stored option keeps the table visible");
        assertFalse(evaluation.evaluate("lensForm", M42_LENS, "mount", Map.of("mount", String.valueOf(m42)))
                .get("shutterOptions").isVisible(), "no option, not on Shutter: hidden");
        assertFalse(evaluation.evaluate("lensForm", null, "mount", Map.of()).get("shutterOptions").isVisible(),
                "no mount, no table");
    }

    @Test
    void everyLensWithAnOptionShowsTheTable() {
        DataFormElement options = form("lensForm").getElements().get("shutterOptions");
        TransactionTemplate readOnly = new TransactionTemplate(tx.getTransactionManager());
        readOnly.setReadOnly(true);
        List<Long> hidden = new ArrayList<>();
        int[] count = {0};
        readOnly.executeWithoutResult(s -> {
            for (CameraLens lens : em.createQuery(
                    "select distinct o.lens from CameraLensShutterOption o", CameraLens.class).getResultList()) {
                count[0]++;
                ExpressionContext context = new ExpressionContext();
                context.put("editor", lens);
                context.put("formState", Map.of());
                if (!Boolean.TRUE.equals(expressions.resolveBoolean(options.getVisibilityRule().getExpressionRef(),
                        context))) hidden.add(lens.getId());
            }
            em.clear();
        });
        assertEquals(826, count[0], "625 + 201 since B3 (V0051, SO); B4 (V0053) adds options, no lens");
        assertEquals(List.of(), hidden, "lenses with options whose table is hidden");
    }

    // ── BG1: a saved lens moved off the Shutter mount (review F1) ──

    /**
     * BG1 (lenses.md L18.33, fix A): a saved lens with an option, moved off
     * the Shutter mount, still shows its option table while it has rows,
     * so the option can be removed and the lens deleted. Before the fix the
     * table was hidden (a hidden GRID is not written on save) and the
     * delete was refused by the reference guard.
     */
    @Test
    void aLensMovedOffTheShutterMountShowsItsOptionsUntilTheyAreGone() {
        long shutter = mounts.findBySourceKey("mount:shutter").orElseThrow().getId();
        long m42 = mounts.findBySourceKey("mount:m42").orElseThrow().getId();
        long version = tx.execute(s -> em.find(CameraLens.class, SHUTTER_LENS).getVersion().getId());
        long[] lens = {save("lensForm", null, null, new LinkedHashMap<>(Map.of("version", version, "mount", shutter,
                "generation", generationOf(shutter), "applicationArea", "ENLARGER", "focalKind", "UNKNOWN")))};
        undo.add(() -> tx.executeWithoutResult(s -> {
            em.createQuery("delete from CameraLensShutterOption o where o.lens.id = :l")
                    .setParameter("l", lens[0]).executeUpdate();
            CameraLens l = em.find(CameraLens.class, lens[0]);
            if (l != null) em.remove(l);
        }));
        assertTrue(evaluation.evaluate("lensForm", lens[0], null, Map.of()).get("shutterOptions").isVisible());
        long option = save("lensShutterOptionForm", null, new ParentLink("lensForm", "shutterOptions", lens[0]),
                new LinkedHashMap<>(Map.of("size", unknownSize(), "certainty", "UNKNOWN")));

        // the mount changes in the form: the table stays, its row is still there
        assertTrue(evaluation.evaluate("lensForm", lens[0], "mount", Map.of("mount", String.valueOf(m42)))
                .get("shutterOptions").isVisible(), "changing the mount keeps the table with its option");
        save("lensForm", lens[0], null, new LinkedHashMap<>(Map.of("mount", m42, "generation", generationOf(m42))));
        assertEquals(Long.valueOf(m42), tx.execute(s -> em.find(CameraLens.class, lens[0]).getMount().getId()));
        assertTrue(evaluation.evaluate("lensForm", lens[0], null, Map.of()).get("shutterOptions").isVisible(),
                "the saved lens off the Shutter mount shows its leftover option");
        assertEquals(1, grids.getGridData("lensForm", "shutterOptions", lens[0], Map.of(), 0, 50).totalCount());

        // the delete is refused while the option is there
        String refused = assertThrows(IllegalStateException.class, () -> views.delete("lenses", lens[0])).getMessage();
        assertTrue(refused.contains("CameraLensShutterOption"), refused);

        // removing the row hides the table and frees the lens
        grids.deleteGridEntity("lensForm", "shutterOptions", option);
        assertFalse(evaluation.evaluate("lensForm", lens[0], null, Map.of()).get("shutterOptions").isVisible(),
                "no rows and not on Shutter: hidden again");
        views.delete("lenses", lens[0]);
        assertNull(tx.execute(s -> em.find(CameraLens.class, lens[0])));
    }

    // ── LB4: a hidden table drops its pending rows (gridElement.md G9.8.2) ──

    private static sciens.cyrodracs.appconfig.PendingChild pendingOption(Map<String, Object> values) {
        sciens.cyrodracs.appconfig.PendingChild c = new sciens.cyrodracs.appconfig.PendingChild();
        c.setDataFormCode("lensShutterOptionForm");
        c.setSourceElementCode("shutterOptions");
        c.setValues(new LinkedHashMap<>(values));
        return c;
    }

    /** Saves a lens with pending options and registers its removal; returns its id. */
    private long saveLensWithOptions(Long id, Map<String, Object> values,
                                     List<sciens.cyrodracs.appconfig.PendingChild> options) {
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        d.setEntityId(id);
        d.setValues(new LinkedHashMap<>(values));
        d.setPendingChildren(new ArrayList<>(options));
        long saved = saveService.save(d).getEntityId();
        if (id == null) removeLensAfterwards(saved);
        return saved;
    }

    private void removeLensAfterwards(long lens) {
        undo.add(() -> tx.executeWithoutResult(s -> {
            em.createQuery("delete from CameraLensShutterOption o where o.lens.id = :l")
                    .setParameter("l", lens).executeUpdate();
            CameraLens l = em.find(CameraLens.class, lens);
            if (l != null) em.remove(l);
        }));
    }

    private Map<String, Object> newLensOn(long mount) {
        long version = tx.execute(s -> em.find(CameraLens.class, SHUTTER_LENS).getVersion().getId());
        return new LinkedHashMap<>(Map.of("version", version, "mount", mount, "generation", generationOf(mount),
                "applicationArea", "ENLARGER", "focalKind", "UNKNOWN"));
    }

    private long optionCount(long lens) {
        return tx.execute(s -> em.createQuery("select count(o) from CameraLensShutterOption o where o.lens.id = :l",
                Long.class).setParameter("l", lens).getSingleResult());
    }

    @Test
    void aNewLensOffTheShutterMountIsSavedWithoutItsPendingOptions() {
        long m42 = mounts.findBySourceKey("mount:m42").orElseThrow().getId();
        long lens = saveLensWithOptions(null, newLensOn(m42),
                List.of(pendingOption(Map.of("size", unknownSize(), "certainty", "UNKNOWN"))));
        assertEquals(0, optionCount(lens), "the hidden table drops its unsaved option");
    }

    @Test
    void aNewLensOnTheShutterMountIsSavedWithItsPendingOption() {
        long shutter = mounts.findBySourceKey("mount:shutter").orElseThrow().getId();
        long lens = saveLensWithOptions(null, newLensOn(shutter),
                List.of(pendingOption(Map.of("size", unknownSize(), "certainty", "UNKNOWN"))));
        assertEquals(1, optionCount(lens));
    }

    @Test
    void aSavedLensOffTheShutterMountWithAStoredOptionKeepsItsPendingOne() {
        long shutter = mounts.findBySourceKey("mount:shutter").orElseThrow().getId();
        long m42 = mounts.findBySourceKey("mount:m42").orElseThrow().getId();
        long lens = saveLensWithOptions(null, newLensOn(shutter),
                List.of(pendingOption(Map.of("size", unknownSize(), "certainty", "UNKNOWN"))));
        save("lensForm", lens, null, new LinkedHashMap<>(Map.of("mount", m42, "generation", generationOf(m42))));
        saveLensWithOptions(lens, Map.of("mount", m42),
                List.of(pendingOption(Map.of("size", unknownSize(), "certainty", "PROBABLE"))));
        assertEquals(2, optionCount(lens), "the table is shown while it has rows (BG1), so its new row is saved");
    }

    @Test
    void aBrokenPendingOptionOfAHiddenTableDoesNotBlockTheSave() {
        long m42 = mounts.findBySourceKey("mount:m42").orElseThrow().getId();
        long lens = saveLensWithOptions(null, newLensOn(m42), List.of(pendingOption(Map.of("size", unknownSize(),
                "fromYear", 1970, "toYear", 1960, "certainty", "GUESSED"))));
        assertEquals(0, optionCount(lens));
    }

    private long generationOf(long mount) {
        return tx.execute(s -> em.createQuery("select g.id from CameraLensMountGeneration g where g.mount.id = :m"
                + " order by g.id", Long.class).setParameter("m", mount).setMaxResults(1).getSingleResult());
    }

    private long save(String form, Long id, ParentLink parent, Map<String, Object> values) {
        DataFormData d = new DataFormData();
        d.setDataFormCode(form);
        d.setEntityId(id);
        d.setParent(parent);
        d.setValues(values);
        return saveService.save(d).getEntityId();
    }

    // ── tables and lists ──────────────────────────────────────────

    @Test
    void aShutterLensShowsItsUnknownOption() {
        GridDataService.GridPagedResult rows = grids.getGridData("lensForm", "shutterOptions", SHUTTER_LENS, Map.of(), 0, 50);
        assertEquals(1, rows.totalCount());
        Map<String, Object> row = rows.items().get(0);
        assertEquals("unknown", row.get("size.shutter.name"));
        assertEquals("unknown", row.get("size.size"));
        assertEquals("UNKNOWN", String.valueOf(row.get("certainty")));
    }

    @Test
    void theShuttersListTheSizesTableAndTheRoleTableShowTheUnknownChain() {
        ViewDataService.PagedResult list = views.getDataPaged("lensShutters", 0, 10);
        assertEquals(7, list.totalCount(), "unknown + the six of B4 (V0053)");
        Map<String, Object> unknown = list.items().stream().filter(r -> "unknown".equals(r.get("name")))
                .findFirst().orElseThrow();
        assertEquals("unknown", unknown.get("producer.company.name"));
        long shutter = ((Number) unknown.get("id")).longValue();
        GridDataService.GridPagedResult sizes = grids.getGridData("lensShutterForm", "sizes", shutter, Map.of(), 0, 50);
        assertEquals(List.of("unknown"), sizes.items().stream().map(r -> r.get("size")).toList());
        assertEquals(1, grids.getGridData("companyForm", "shutterRoles", unknownCompany(), Map.of(), 0, 50).totalCount());
        assertEquals("unknown · unknown",
                selects.renderOne("allShutterSizes", "shutterSizeCaption", unknownSize()).orElseThrow());
    }

    @Test
    void aLensWithANamedShutterShowsTheExportOptions() {
        // B4 (V0053): lens 2061 Color-Heliar 105 mm f/3.5 on Shutter
        GridDataService.GridPagedResult rows = grids.getGridData("lensForm", "shutterOptions", 2061L, Map.of(), 0, 50);
        assertEquals(2, rows.totalCount());
        assertEquals(List.of("Synchro-Compur", "unknown"),
                rows.items().stream().map(r -> r.get("size.shutter.name")).sorted().toList());
        assertTrue(rows.items().stream().allMatch(r -> "PROBABLE".equals(String.valueOf(r.get("certainty")))));
        Map<String, Object> copal = views.getDataPaged("lensShutters", 0, 10).items().stream()
                .filter(r -> "Copal".equals(r.get("name"))).findFirst().orElseThrow();
        GridDataService.GridPagedResult sizes = grids.getGridData("lensShutterForm", "sizes",
                ((Number) copal.get("id")).longValue(), Map.of(), 0, 50);
        assertEquals(List.of("0", "1", "3", "unknown"),
                sizes.items().stream().map(r -> String.valueOf(r.get("size"))).sorted().toList());
    }

    // ── adding an option on a Shutter lens (Done when of A4b) ─────

    @Test
    void anOptionIsAddedOnAShutterLens() {
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensShutterOptionForm");
        d.setValues(new LinkedHashMap<>(Map.of("size", unknownSize(), "fromYear", 1960, "toYear", 1970,
                "certainty", "PROBABLE")));
        d.setParent(new ParentLink("lensForm", "shutterOptions", SHUTTER_LENS));
        long id = saveService.save(d).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensShutterOption.class, id))));
        tx.executeWithoutResult(s -> {
            CameraLensShutterOption o = em.find(CameraLensShutterOption.class, id);
            assertEquals(SHUTTER_LENS, o.getLens().getId());
            assertEquals(Certainty.PROBABLE, o.getCertainty());
            assertEquals(1960, o.getFromYear());
        });
        assertEquals(2, grids.getGridData("lensForm", "shutterOptions", SHUTTER_LENS, Map.of(), 0, 50).totalCount());

        DataFormData bad = new DataFormData();
        bad.setDataFormCode("lensShutterOptionForm");
        bad.setValues(new LinkedHashMap<>(Map.of("size", unknownSize(), "fromYear", 1970, "toYear", 1960,
                "certainty", "GUESSED")));
        bad.setParent(new ParentLink("lensForm", "shutterOptions", SHUTTER_LENS));
        String message = assertThrows(RuntimeException.class, () -> saveService.save(bad)).getMessage();
        assertTrue(message.contains("Must not be before fromYear."), message);
    }
}
