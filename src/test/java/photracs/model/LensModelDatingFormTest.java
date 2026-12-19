package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.EntityTypeRegistry;
import sciens.cyrodracs.appconfig.DataForm;
import sciens.cyrodracs.appconfig.DataFormData;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.appconfig.DataFormElementType;
import sciens.cyrodracs.appconfig.EntityRenderer;
import sciens.cyrodracs.appconfig.SortField;
import sciens.cyrodracs.appconfig.TableColumn;
import sciens.cyrodracs.appconfig.ValidityResult;
import sciens.cyrodracs.appconfig.ViewNode;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.EntitySelectService;
import sciens.cyrodracs.appconfig.service.ViewDataService;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Model dating on the form, list and rules, phase A2c of the lens model
 * update (migration V0028; lenses.md L18.12, L18.19; decisions MDT, DC, DF,
 * IB; mock-up MA2C = A; review gap 7): the dating block on the model form in
 * mock-up order, the save rules of MDT, the lists and the model caption.
 * Model 2361 "Elmarit-R 35 mm f/2,8" is the L18.12 example (1964 / 1964 /
 * false / 1996 / 1996 / false / SURE). Saved records are put back.
 */
@SpringBootTest
class LensModelDatingFormTest {

    private static final long ELMARIT = 2361L;
    private static final Set<String> OLD = Set.of("year", "yearTo", "doubtful");

    @Autowired AppConfigStore store;
    @Autowired EntityTypeRegistry entityTypes;
    @Autowired DataFormPersistenceService persistence;
    @Autowired DataFormSaveService saveService;
    @Autowired EntitySelectService selects;
    @Autowired ViewDataService viewData;
    @Autowired CameraLensModelRepository models;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private Map<String, DataFormElement> elements() {
        return store.getAppConfig().getDataForms().get("lensModelForm").getElements();
    }

    private Map<String, String> check(long id, Object... kv) {
        Map<String, Object> values = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) values.put((String) kv[i], kv[i + 1]);
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensModelForm");
        d.setEntityId(id);
        d.setValues(values);
        Map<String, String> out = new LinkedHashMap<>();
        for (ValidityResult r : persistence.check(d)) out.put(r.getElement(), r.getMessage());
        return out;
    }

    // ── the dating block (MA2C = A) ───────────────────────────────────

    @Test
    void theDatingBlockFollowsTheChosenMockUp() {
        List<String> codes = List.copyOf(elements().keySet());
        int kind = codes.indexOf("description"); // summary and description sit between kind and the dating (B7, V0048)
        assertEquals(List.of("fromEarliest", "fromLatest", "fromCirca", "toEarliest", "toLatest", "toOngoing",
                "datingCertainty", "datingReason", "format"), codes.subList(kind + 1, kind + 10),
                "each tick right after its two years, then certainty and reason");
        Map<String, DataFormElement> e = elements();
        Map<String, DataFormElementType> types = Map.of(
                "fromEarliest", DataFormElementType.YEAR_PICKER, "fromLatest", DataFormElementType.YEAR_PICKER,
                "fromCirca", DataFormElementType.CHECKBOX, "toEarliest", DataFormElementType.YEAR_PICKER,
                "toLatest", DataFormElementType.YEAR_PICKER, "toOngoing", DataFormElementType.CHECKBOX,
                "datingCertainty", DataFormElementType.SELECT, "datingReason", DataFormElementType.INPUT_STRING);
        types.forEach((code, type) -> {
            assertEquals(type, e.get(code).getType(), code);
            assertEquals(code, e.get(code).bindingPath(), code);
            assertNull(e.get(code).getBindingProblem(), code);
            assertTrue(e.get(code).canWrite(), code);
            assertEquals(code.equals("datingCertainty"), e.get(code).isMandatory(), code);
        });
        assertEquals(List.of("SURE", "PROBABLE", "GUESSED", "UNKNOWN"), e.get("datingCertainty").getOptions());
        assertEquals(Map.of("fromEarliest", "lensModelFromEarliestValid", "fromLatest", "lensModelFromLatestValid",
                        "toEarliest", "lensModelToEarliestValid", "toLatest", "lensModelToLatestValid",
                        "toOngoing", "lensModelToOngoingValid"),
                Map.of("fromEarliest", e.get("fromEarliest").getValidityRule().getExpressionRef(),
                        "fromLatest", e.get("fromLatest").getValidityRule().getExpressionRef(),
                        "toEarliest", e.get("toEarliest").getValidityRule().getExpressionRef(),
                        "toLatest", e.get("toLatest").getValidityRule().getExpressionRef(),
                        "toOngoing", e.get("toOngoing").getValidityRule().getExpressionRef()));
        assertTrue(store.getIssues().stream().noneMatch(i -> i.toString().contains("lensModel")),
                store.getIssues().toString());
    }

    // ── the save rules of MDT ─────────────────────────────────────────

    @Test
    void theStoredExampleIsValid() {
        assertEquals(Map.of(), check(ELMARIT));
    }

    @Test
    void fromLatestIsNotBeforeFromEarliest() {
        assertEquals(Map.of("fromLatest", "Must not be before fromEarliest."), check(ELMARIT, "fromLatest", 1960));
        assertEquals(Map.of(), check(ELMARIT, "fromLatest", 1964));
    }

    @Test
    void toLatestIsNotBeforeToEarliestNorFromEarliest() {
        assertEquals(Map.of("toLatest", "Must not be before toEarliest."), check(ELMARIT, "toLatest", 1990));
        assertEquals(Map.of("toLatest", "Must not be before fromEarliest."),
                check(ELMARIT, "fromEarliest", 2000, "fromLatest", 2000, "toEarliest", null));
        // no rule fromLatest <= toLatest (L18.19 A2b, review 11 F9)
        assertEquals(Map.of(), check(ELMARIT, "fromLatest", 2000));
    }

    @Test
    void stillMadeNeedsEmptyToYears() {
        assertEquals(Map.of("toOngoing", "Only with empty toEarliest and toLatest."),
                check(ELMARIT, "toOngoing", true));
        assertEquals(Map.of(), check(ELMARIT, "toOngoing", true, "toEarliest", null, "toLatest", null));
    }

    @Test
    void aYearOutsideTheRangeGivesTheYearMessage() {
        String range = "Year must be between 1700 and " + (java.time.Year.now().getValue() + 1) + ".";
        assertEquals(Map.of("fromEarliest", range), check(ELMARIT, "fromEarliest", 1699));
        assertEquals(Map.of("toEarliest", range), check(ELMARIT, "toEarliest", 1699));
    }

    @Test
    void theDatingFieldsAreSavedAndAModelNeedsADatingCertainty() {
        CameraLensModel before = models.findById(ELMARIT).orElseThrow();
        undo.add(() -> tx.executeWithoutResult(s -> {
            CameraLensModel m = models.findById(ELMARIT).orElseThrow();
            m.setFromCirca(before.getFromCirca());
            m.setDatingReason(before.getDatingReason());
            m.setDatingCertainty(before.getDatingCertainty());
            models.save(m);
        }));
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensModelForm");
        d.setEntityId(ELMARIT);
        d.setValues(new LinkedHashMap<>(Map.of("fromCirca", true, "datingReason", "Leica catalogue 1964",
                "datingCertainty", "PROBABLE")));
        saveService.save(d);
        CameraLensModel m = models.findById(ELMARIT).orElseThrow();
        assertEquals(Boolean.TRUE, m.getFromCirca());
        assertEquals("Leica catalogue 1964", m.getDatingReason());
        assertEquals(Certainty.PROBABLE, m.getDatingCertainty());
        assertEquals(1964, m.getFromEarliest(), "not sent, kept");

        DataFormData empty = new DataFormData();
        empty.setDataFormCode("lensModelForm");
        empty.setEntityId(ELMARIT);
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("datingCertainty", null);
        empty.setValues(values);
        String refusal = assertThrows(IllegalArgumentException.class, () -> saveService.save(empty)).getMessage();
        assertTrue(refusal.contains("datingCertainty"), refusal);
    }

    // ── lists and caption ─────────────────────────────────────────────

    private static ViewNode find(Collection<ViewNode> nodes, String code) {
        for (ViewNode n : nodes) {
            if (code.equals(n.getCode())) return n;
            ViewNode hit = find(n.getChildren(), code);
            if (hit != null) return hit;
        }
        return null;
    }

    @Test
    void theModelListShowsTheDatingCertaintyInsteadOfDoubtful() {
        ViewNode list = find(store.getAppConfig().getViewTree().values(), "lensModels");
        List<String> keys = list.getTableColumns().stream().map(TableColumn::getKey).toList();
        assertTrue(keys.containsAll(List.of("fromEarliest", "datingCertainty")), keys.toString());
        ViewDataService.PagedResult page = viewData.getDataPaged("lensModels", 0, 20);
        assertTrue(page.items().stream().allMatch(r -> r.get("datingCertainty") != null), page.items().toString());
    }

    @Test
    void theModelCaptionShowsTheEarliestFromYear() {
        EntityRenderer caption = store.getAppConfig().getEntityRenderers().get("lensModelCaption");
        assertEquals(List.of("name", "fromEarliest"), caption.getSortFields().stream().map(SortField::getField).toList());
        // the model select is on the version form since A3c-2 (V0035)
        var hits = selects.candidatesFor("lensVersionForm", "model", null, Map.of(), "Elmarit-R 35 mm f/2,8", null);
        assertTrue(hits.getItems().stream().anyMatch(o -> o.getLabel().equals("Elmarit-R 35 mm f/2,8 (1964)")),
                hits.getItems().toString());
    }

    // ── done when: nothing stored names the old fields ────────────────

    @Test
    void noFormListOrCaptionNamesTheModelsOldYearOrDoubtful() {
        List<String> found = new ArrayList<>();
        for (DataForm f : store.getAppConfig().getDataForms().values()) {
            if (f.getEntity() == null || !CameraLensModel.class.getName().equals(entityTypes.classOf(f.getEntity()).getName())) continue;
            for (DataFormElement e : f.getElements().values()) {
                if (OLD.contains(e.bindingPath())) found.add(f.getCode() + "." + e.getCode());
            }
        }
        collectColumns(store.getAppConfig().getViewTree().values(), found);
        for (EntityRenderer r : store.getAppConfig().getEntityRenderers().values()) {
            if (r.getTemplate() != null && r.getTemplate().matches("(?s).*\\{\\{[#/]?(year|yearTo|doubtful)}}.*")
                    && "lensModelCaption".equals(r.getCode())) {
                found.add(r.getCode());
            }
        }
        assertEquals(List.of(), found);
    }

    private static void collectColumns(Collection<ViewNode> nodes, List<String> found) {
        for (ViewNode n : nodes) {
            for (TableColumn c : n.getTableColumns() == null ? List.<TableColumn>of() : n.getTableColumns()) {
                String key = c.getKey();
                if (key == null) continue;
                boolean modelKey = n.getCode().equals("lensModels") ? OLD.contains(key)
                        : key.equals("model.year") || key.equals("model.yearTo") || key.equals("model.doubtful");
                if (modelKey) found.add(n.getCode() + "." + c.getCode());
            }
            collectColumns(n.getChildren(), found);
        }
    }
}
