package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.graphql.ExecutionGraphQlService;
import org.springframework.graphql.support.DefaultExecutionGraphQlRequest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectRepository;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService;
import sciens.cyrodracs.appconfig.service.AppConfigMutationService;
import sciens.cyrodracs.appconfig.service.DataFormEvaluationService;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.web.AddNodeRequest;
import sciens.cyrodracs.appconfig.web.ChildValue;
import photracs.model.CameraLens;
import photracs.model.CameraLensRepository;
import photracs.model.FocalKind;
import photracs.model.CameraLensModel;
import photracs.model.CameraLensModelRepository;
import sciens.cyrodracs.expression.EditorEntityBuilder;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Validity rules (FC1, `validity.md` VR), on the test forms e2eValidity
 * (lens models), e2eValidityParent (lens producers with a table of lens
 * models) and e2eLensValidity (lenses) from test-config.sql. Model 1 is a
 * WIDE lens (2011–2018, design 6/5) of producer 187. The year fields bind
 * fromEarliest and toLatest (lens model update A2c). The focal part is on
 * the lens form since lens model update A3b-2 (focal moved to the lens):
 * lens 1 is UNIFOCAL 10, lens 2 VARIOFOCAL 11–27.5 with largest aperture
 * tele 5.6. Saved records are put back afterwards.
 */
@SpringBootTest
class ValidityRuleTest {

    @Autowired DataFormPersistenceService persistence;
    @Autowired DataFormSaveService saveService;
    @Autowired DataFormEvaluationService evaluation;
    @Autowired EditorEntityBuilder editorEntityBuilder;
    @Autowired CameraLensModelRepository models;
    @Autowired CameraLensRepository lenses;
    @Autowired ExecutionGraphQlService graphQl;
    @Autowired TransactionTemplate tx;
    @Autowired AppConfigStore store;
    @Autowired AppConfigChangeService changes;
    @Autowired AppConfigMutationService mutations;
    @Autowired AppConfigObjectRepository objects;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    /** Puts model {@code id} back as it is now, after the test. */
    private CameraLensModel keep(long id) {
        CameraLensModel before = models.findById(id).orElseThrow();
        undo.add(() -> tx.executeWithoutResult(s -> {
            CameraLensModel m = models.findById(id).orElseThrow();
            m.setName(before.getName());
            m.setKind(before.getKind());
            m.setFromEarliest(before.getFromEarliest());
            m.setToLatest(before.getToLatest());
            m.setDatingReason(before.getDatingReason());
            models.save(m);
        }));
        return before;
    }

    /** Puts lens {@code id} back as it is now, after the test. */
    private CameraLens keepLens(long id) {
        CameraLens before = lenses.findById(id).orElseThrow();
        undo.add(() -> tx.executeWithoutResult(s -> {
            CameraLens l = lenses.findById(id).orElseThrow();
            l.setFocalKind(before.getFocalKind());
            l.setFromEarliest(before.getFromEarliest());
            l.setFocalMin(before.getFocalMin());
            l.setFocalMax(before.getFocalMax());
            l.setLargestApertureTele(before.getLargestApertureTele());
            lenses.save(l);
        }));
        return before;
    }

    private static DataFormData form(String code, Long id, Map<String, Object> values, PendingChild... children) {
        DataFormData d = new DataFormData();
        d.setDataFormCode(code);
        d.setEntityId(id);
        d.setValues(new LinkedHashMap<>(values));
        d.setPendingChildren(new ArrayList<>(List.of(children)));
        return d;
    }

    private static Map<String, Object> values(Object... kv) {
        Map<String, Object> m = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) m.put((String) kv[i], kv[i + 1]);
        return m;
    }

    private Map<String, String> check(Long id, Map<String, Object> values) {
        Map<String, String> out = new LinkedHashMap<>();
        for (ValidityResult r : persistence.check(form("e2eValidity", id, values))) {
            assertNull(out.put(r.getElement(), r.getMessage()), "one message per element");
        }
        return out;
    }

    private Map<String, String> checkLens(Long id, Map<String, Object> values) {
        Map<String, String> out = new LinkedHashMap<>();
        for (ValidityResult r : persistence.check(form(LENS_FORM, id, values))) {
            assertNull(out.put(r.getElement(), r.getMessage()), "one message per element");
        }
        return out;
    }

    private static final String LENS_FORM = "e2eLensValidity";

    private String refusal(DataFormData data) {
        return assertThrows(IllegalArgumentException.class, () -> saveService.save(data)).getMessage();
    }

    // ── Messages ──────────────────────────────────────────────────────

    @Test
    void aRuleWithItsOwnMessageAndOneWithTheStandardText() {
        assertEquals(Map.of("e2eVYear", "Year must be between 1700 and 2100."),
                check(1L, values("e2eVYear", 1600)));
        // Cross-field: a snippet cannot override getMessage, so the standard text
        assertEquals(Map.of("e2eVYearTo", "Invalid value"),
                check(1L, values("e2eVYear", 2000, "e2eVYearTo", 1990)));
        assertEquals(Map.of(), check(1L, values("e2eVYear", 2000, "e2eVYearTo", 2000)));
    }

    @Test
    void theCheckCollectsEveryMessageAndSeesTheStoredRecord() {
        // e2eVYearTo (toLatest) is not sent: the rule reads the stored 2018 against the new 2020
        assertEquals(Map.of("e2eVYearTo", "Invalid value",
                        "e2eVDesign", "Design bad is not allowed."),
                check(1L, values("e2eVYear", 2020, "e2eVDesign", "bad")));
        // A new record: only what the form sends
        assertEquals(Map.of("e2eVYear", "Year must be between 1700 and 2100."),
                check(null, values("e2eVName", "new", "e2eVYear", 3000)));
    }

    @Test
    void theCheckWritesNothing() {
        CameraLensModel before = keep(1L);
        check(1L, values("e2eVYear", 1600, "e2eVName", "changed by the check"));
        CameraLensModel after = models.findById(1L).orElseThrow();
        assertEquals(before.getFromEarliest(), after.getFromEarliest());
        assertEquals(before.getName(), after.getName());
    }

    // ── Save ──────────────────────────────────────────────────────────

    @Test
    void saveRefusesARecordThatBreaksARuleAndStopsAtTheFirst() {
        CameraLensModel before = keep(1L);
        String message = refusal(form("e2eValidity", 1L,
                values("e2eVYear", 1600, "e2eVYearTo", 1500, "e2eVName", "not saved")));
        assertEquals("Field 'e2eVYear': Year must be between 1700 and 2100.", message);
        assertEquals(before.getName(), models.findById(1L).orElseThrow().getName());
    }

    @Test
    void saveAcceptsAValidRecord() {
        keep(1L);
        saveService.save(form("e2eValidity", 1L, values("e2eVYear", 2010, "e2eVYearTo", 2019)));
        CameraLensModel m = models.findById(1L).orElseThrow();
        assertEquals(2010, m.getFromEarliest());
        assertEquals(2019, m.getToLatest());
    }

    // ── Wrong kind of value (B4) ──────────────────────────────────────

    @Test
    void aDecimalInAWholeNumberFieldIsAMessageOfThatField() {
        // The year rule does not run on a value that could not be set
        assertEquals(Map.of("e2eVYear", "whole number expected"), check(1L, values("e2eVYear", 19.5)));
        assertEquals(Map.of("e2eVYear", "whole number expected"), check(1L, values("e2eVYear", "19.5")));
        assertEquals(Map.of("e2eVYear", "number too large"), check(1L, values("e2eVYear", "99999999999")));
        assertEquals(Map.of("e2eVFocalFrom", "number too large"), checkLens(1L, values("e2eVFocalFrom", "1e400")));
        keep(1L);
        assertEquals("Field 'e2eVYear': whole number expected",
                refusal(form("e2eValidity", 1L, values("e2eVYear", 19.5))));
    }

    @Test
    void theFormEvaluationKeepsWorkingWithAWrongNumber() {
        // The record the expressions see leaves the year empty; the focal kind still counts
        Map<String, ElementState> states = evaluation.evaluate(LENS_FORM, 1L, null,
                Map.of("fromEarliest", "19.5", "focalKind", "VARIOFOCAL"));
        assertTrue(states.get("e2eVFocalTo").isVisible());
        CameraLensModel built = tx.execute(s -> editorEntityBuilder.buildFromFormState(CameraLensModel.class, null,
                Map.of("fromEarliest", "19.5", "name", "x", "producer", "not a number")));
        assertNull(built.getFromEarliest());
        assertNull(built.getProducer());
        assertEquals("x", built.getName());
    }

    // ── Hidden and locked fields ─────────────────────────────────────

    @Test
    void aHiddenFieldIsSavedEmptyAndItsMandatoryAndRuleAreSkipped() {
        keepLens(2L);
        // The stored zoom becomes a prime: focal to is hidden; it is
        // mandatory and its value breaks its rule, yet Save succeeds
        assertEquals(Map.of(), checkLens(2L, values("e2eVFocalKind", "UNIFOCAL", "e2eVFocalTo", 5)));
        saveService.save(form(LENS_FORM, 2L, values("e2eVFocalKind", "UNIFOCAL", "e2eVFocalTo", 5)));
        CameraLens l = lenses.findById(2L).orElseThrow();
        assertEquals(FocalKind.UNIFOCAL, l.getFocalKind());
        assertNull(l.getFocalMax(), "a field that does not apply has no value");
    }

    @Test
    void aHiddenFieldIsEmptiedEvenWhenTheFormDoesNotSendIt() {
        keepLens(2L);
        saveService.save(form(LENS_FORM, 2L, values("e2eVFocalKind", "UNKNOWN")));
        assertNull(lenses.findById(2L).orElseThrow().getFocalMax());
    }

    @Test
    void aVisibleMandatoryFieldStillBlocks() {
        keepLens(2L);
        String message = refusal(form(LENS_FORM, 2L, values("e2eVFocalKind", "RANGE", "e2eVFocalTo", null)));
        assertEquals("Field 'e2eVFocalTo' is mandatory and must not be empty", message);
        assertEquals(Map.of("e2eVFocalTo", "Invalid value"),
                checkLens(2L, values("e2eVFocalFrom", 30, "e2eVFocalTo", 20)));
    }

    @Test
    void aLockedFieldKeepsItsStoredValueAndItsRuleIsSkipped() {
        CameraLens before = keepLens(2L);
        // e2eVApertureTo is locked and its rule always fails
        assertEquals(Map.of(), checkLens(2L, values("e2eVApertureTo", 9.9)));
        saveService.save(form(LENS_FORM, 2L, values("e2eVApertureTo", 9.9, "e2eVFromYear", 2011)));
        CameraLens after = lenses.findById(2L).orElseThrow();
        assertEquals(5.6, before.getLargestApertureTele());
        assertEquals(before.getLargestApertureTele(), after.getLargestApertureTele());
        assertEquals(2011, after.getFromEarliest());
    }

    // ── Rules that cannot decide ─────────────────────────────────────

    @Test
    void aRuleThatCrashesOrGivesNoAnswerBlocksWithAMessage() {
        assertEquals(Map.of("e2eVDesign", "Could not be checked"), check(1L, values("e2eVDesign", "crash")));
        assertEquals(Map.of("e2eVDesign", "Could not be checked"), check(1L, values("e2eVDesign", "none")));
        keep(1L);
        assertEquals("Field 'e2eVDesign': Could not be checked",
                refusal(form("e2eValidity", 1L, values("e2eVDesign", "crash"))));
    }

    @Test
    void aVisibilityRuleThatCannotDecideKeepsTheValueAndBlocksSave() {
        CameraLensModel before = keep(1L);
        assertEquals(Map.of("e2eVDesign", "Could not be checked"), check(1L, values("e2eVName", "visCrash 1")));
        assertEquals(Map.of("e2eVDesign", "Could not be checked"), check(1L, values("e2eVName", "visNone 1")));
        assertEquals("Field 'e2eVDesign': Could not be checked",
                refusal(form("e2eValidity", 1L, values("e2eVName", "visNone 1"))));
        CameraLensModel after = models.findById(1L).orElseThrow();
        assertEquals(before.getDatingReason(), after.getDatingReason());
        assertEquals(before.getName(), after.getName());
    }

    // ── Pending rows ─────────────────────────────────────────────────

    private static PendingChild row(Map<String, Object> values) {
        PendingChild c = new PendingChild();
        c.setDataFormCode("e2eValidity");
        c.setSourceElementCode("e2eVPModels");
        c.setValues(new LinkedHashMap<>(values));
        return c;
    }

    @Test
    void aPendingRowThatBreaksARuleIsNamed() {
        long before = models.count();
        DataFormData data = form("e2eValidityParent", 187L, values(),
                row(values("e2eVName", "vr-ok-" + System.nanoTime(), "e2eVYear", 2000)),
                row(values("e2eVName", "vr-bad-" + System.nanoTime(), "e2eVYear", 1500)));
        List<ValidityResult> results = persistence.check(data);
        assertEquals(1, results.size(), results.toString());
        assertEquals("e2eVPModels", results.get(0).getElement());
        assertEquals("Row 2: field 'e2eVYear': Year must be between 1700 and 2100.", results.get(0).getMessage());
        assertEquals("Table 'e2eVPModels' row 2: field 'e2eVYear': Year must be between 1700 and 2100.",
                refusal(data));
        assertEquals(before, models.count(), "nothing saved");
    }

    @Test
    void aRowCheckedWithoutItsParentPasses() {
        // The row editor of an unsaved parent checks without a parent
        assertEquals(List.of(), persistence.check(form("e2eValidity", null, values("e2eVName", "row", "e2eVYear", 1999))));
    }

    @Test
    void aRuleThatReadsTheParentFailsOnlyWithTheParent() {
        // e2eYearInRange: not before the producer's first year (187: 1932).
        // Without a parent (row editor of an unsaved producer) it passes;
        // as a pending row of producer 187 it is named (CW51A W5b test case).
        assertEquals(List.of(), persistence.check(form("e2eValidity", null, values("e2eVName", "row", "e2eVYear", 1920))));
        List<ValidityResult> results = persistence.check(form("e2eValidityParent", 187L, values(),
                row(values("e2eVName", "vr-early-" + System.nanoTime(), "e2eVYear", 1920))));
        assertEquals(1, results.size(), results.toString());
        assertEquals("Row 1: field 'e2eVYear': Year must not be before the producer's first year 1932.",
                results.get(0).getMessage());
    }

    // ── GraphQL ──────────────────────────────────────────────────────

    @Test
    void theCheckIsAGraphQlQuery() {
        var request = new DefaultExecutionGraphQlRequest(
                "query { checkDataForm(input: {dataFormCode: \"e2eValidity\", entityId: 1,"
                        + " values: {e2eVYear: 1600, e2eVYearTo: 2018}}) { element message } }",
                null, null, null, "vr1", Locale.ROOT);
        var response = graphQl.execute(request).block();
        assertTrue(response.getErrors().isEmpty(), response.getErrors().toString());
        Map<String, Object> data = response.getData();
        assertEquals(List.of(Map.of("element", "e2eVYear", "message", "Year must be between 1700 and 2100.")),
                data.get("checkDataForm"));
    }

    // ── Integrity ────────────────────────────────────────────────────

    private long idOf(String code) {
        return tx.execute(s -> objects.findAll().stream().filter(o -> code.equals(o.getCode()))
                .findFirst().orElseThrow().getId());
    }

    private boolean hasIssue(String code, String text) {
        return store.getIssues().stream().anyMatch(i -> i.code().equals(code) && i.message().contains(text));
    }

    @Test
    void theIntegrityCheckReportsAWrongOrMissingExpression() {
        long element = 100871L; // e2eVFocalFrom of e2eLensValidity, no rule yet
        undo.add(store::reload);
        long root = store.getAppConfig().getId();
        changes.apply(() -> mutations.addNode(new AddNodeRequest(root, "Expression", "vrScalar", null)));
        long scalar = idOf("vrScalar");
        undo.add(() -> changes.apply(() -> mutations.deleteNode(scalar)));
        changes.apply(() -> mutations.setChildValues(scalar, null, List.of(
                new ChildValue("ExpressionType", null, "INJECTABLE_SNIPPET"),
                new ChildValue("InjectableBaseClass", null, "SCALAR_VALUE"),
                new ChildValue("ExpressionBody", "setResult(\"1\");", null))));

        changes.apply(() -> mutations.setChildValues(element, null,
                List.of(new ChildValue("ValidityRule/ValidityExpressionRef", "vrScalar", null))));
        undo.add(() -> changes.apply(() -> mutations.setChildValues(element, null,
                List.of(new ChildValue("ValidityRule/ValidityExpressionRef", null, null)))));
        assertNotNull(store.getAppConfig().getDataForms().get(LENS_FORM).getElements()
                .get("e2eVFocalFrom").getValidityRule());
        assertTrue(hasIssue("WRONG_EXPRESSION_KIND", "validity expression 'vrScalar'"), store.getIssues().toString());

        changes.apply(() -> mutations.setChildValues(element, null,
                List.of(new ChildValue("ValidityRule/ValidityExpressionRef", "vrNoSuchExpression", null))));
        assertTrue(hasIssue("DANGLING_REFERENCE", "validity expression 'vrNoSuchExpression'"),
                store.getIssues().toString());
    }

    @Test
    void theTestConfigurationHasNoIssueOfItsRules() {
        assertFalse(store.getIssues().stream().anyMatch(i -> i.message().contains("e2eValidity")
                        || i.message().contains(LENS_FORM) || i.message().contains("e2eHasFocalRange")),
                store.getIssues().toString());
    }
}
