package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.graphql.ExecutionGraphQlService;
import org.springframework.graphql.ResponseError;
import org.springframework.graphql.execution.ErrorType;
import org.springframework.graphql.support.DefaultExecutionGraphQlRequest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectRepository;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService;
import sciens.cyrodracs.appconfig.service.AppConfigMutationService;
import sciens.cyrodracs.appconfig.service.DataFormEvaluationService;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.service.FilterExecutor;
import sciens.cyrodracs.appconfig.web.AddNodeRequest;
import sciens.cyrodracs.appconfig.web.ChildValue;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Gaps found while updating the guides after the bug-fix plan (2026-12-12),
 * on the test form e2eFields (test-config.sql; element e2eName 100010,
 * camera 1 is not named "ok…").
 */
@SpringBootTest
class GuideFindingsTest {

    @Autowired AppConfigStore store;
    @Autowired AppConfigChangeService changes;
    @Autowired AppConfigMutationService mutations;
    @Autowired AppConfigObjectRepository objects;
    @Autowired DataFormPersistenceService persistence;
    @Autowired DataFormEvaluationService evaluation;
    @Autowired ExecutionGraphQlService graphQl;
    @Autowired TransactionTemplate tx;
    @Autowired FilterExecutor filterExecutor;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
        store.reload();
    }

    private long idOf(String code) {
        return tx.execute(s -> objects.findAll().stream().filter(o -> code.equals(o.getCode()))
                .findFirst().orElseThrow().getId());
    }

    private void expression(String code, String baseClass, String body) {
        long root = store.getAppConfig().getId();
        changes.apply(() -> mutations.addNode(new AddNodeRequest(root, "Expression", code, null)));
        long id = idOf(code);
        undo.add(() -> changes.apply(() -> mutations.deleteNode(id)));
        changes.apply(() -> mutations.setChildValues(id, null, List.of(
                new ChildValue("ExpressionType", null, "INJECTABLE_SNIPPET"),
                new ChildValue("InjectableBaseClass", null, baseClass),
                new ChildValue("ExpressionBody", body, null))));
    }

    /** Sets a value of an element; the clean-up puts back {@code previous}. */
    private void elementValue(long elementId, String path, String value, String previous) {
        changes.apply(() -> mutations.setChildValues(elementId, null, List.of(new ChildValue(path, value, null))));
        undo.add(() -> changes.apply(() -> mutations.setChildValues(elementId, null,
                List.of(new ChildValue(path, previous, null)))));
    }

    private boolean hasIssue(String code) {
        return store.getIssues().stream().anyMatch(i -> i.code().equals(code));
    }

    @Test
    void aRuleMustNameABooleanExpression() {
        expression("gfScalar", "SCALAR_VALUE", "setResult(1);");
        elementValue(100010L, "VisibilityRule/VisibilityExpressionRef", "gfScalar", null);
        assertTrue(hasIssue("WRONG_EXPRESSION_KIND"), store.getIssues().toString());
    }

    @Test
    void aRefusedMutationIsABadRequest() {
        // An element under an element: wrong parent type
        var request = new DefaultExecutionGraphQlRequest(
                "mutation { addDataFormElement(input: {parentFormId: 100010, code: \"gfWrongParent\"}) { id } }",
                null, null, null, "gf1", Locale.ROOT);
        List<ResponseError> errors = graphQl.execute(request).block().getErrors();
        assertFalse(errors.isEmpty());
        assertEquals(ErrorType.BAD_REQUEST, errors.get(0).getErrorType(), errors.toString());
    }

    @Test
    void anEditabilityRuleSeesTheStoredRecordOrTheValuesOfANewOne() {
        expression("gfOkName", "BOOLEAN_VALUE",
                "photracs.model.Camera c = (photracs.model.Camera) getInjectionContext().getEditorEntity();"
                        + " setResult(c != null && c.getName() != null && c.getName().startsWith(\"ok\"));");
        elementValue(100010L, "EditabilityRule/EditabilityExpressionRef", "gfOkName", null);

        // A new record (a pending grid row too): the typed values decide
        assertEquals(Boolean.TRUE, evaluation.evaluate("e2eFields", null, null, Map.of("name", "ok new"))
                .get("e2eName").getEditable());
        assertTrue(check(null, "ok new").containsKey("e2eName"));
        assertFalse(check(null, "no new").containsKey("e2eName"));

        // An existing record: as stored, typing "ok" does not unlock it
        assertEquals(Boolean.FALSE, evaluation.evaluate("e2eFields", 1L, null, Map.of("name", "ok typed"))
                .get("e2eName").getEditable());
        assertFalse(check(1L, "ok typed").containsKey("e2eName"));
    }

    private Map<String, Object> check(Long entityId, String name) {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("e2eName", name);
        DataFormData data = new DataFormData();
        data.setDataFormCode("e2eFields");
        data.setEntityId(entityId);
        data.setValues(values);
        persistence.checkBeforeSave(data);
        return data.getValues();
    }

    @Test
    void aBrokenBindingIsMarkedAndNeverWritten() {
        elementValue(100010L, "DataBinding", "noSuchAttribute", "name");
        DataFormElement el = store.getAppConfig().getDataForms().get("e2eFields").getElements().get("e2eName");
        assertNotNull(el.getBindingProblem());
        assertTrue(el.getBindingProblem().contains("noSuchAttribute"));
        assertFalse(el.canWrite());
    }

    @Test
    void columnsSortByTheTemplateWhenTheRendererHasNoSortFields() {
        EntityRenderer renderer = new EntityRenderer();
        renderer.setEntityType("CAMERA_LENS_MOUNT");
        renderer.setTemplate("{{name}} ({{producer.company.name}}){{#name}}{{noSuch}}{{/name}}{{name}}");
        assertEquals(List.of("name", "producer.company.name"),
                filterExecutor.shownTextSortFields(renderer).stream().map(SortField::getField).toList());
    }

    @Test
    void anIncompleteContextBindingIsHinted() {
        // On the test table e2eMounts (100220); bindings hang on the GRID
        // since G9c2
        changes.apply(() -> mutations.addNode(new AddNodeRequest(100220L, "ContextBinding", "gfBinding", null)));
        long binding = idOf("gfBinding");
        undo.add(() -> changes.apply(() -> mutations.deleteNode(binding)));
        assertTrue(hasIssue("INCOMPLETE_CONTEXT_BINDING"));
    }
}
