package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.graphql.ExecutionGraphQlResponse;
import org.springframework.graphql.ExecutionGraphQlService;
import org.springframework.graphql.ResponseError;
import org.springframework.graphql.execution.ErrorType;
import org.springframework.graphql.support.DefaultExecutionGraphQlRequest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.EntityTypeRegistry.UnknownEntityTypeException;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectEntity;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectRepository;
import sciens.cyrodracs.appconfig.persistence.AppConfigTypeRepository;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService;
import sciens.cyrodracs.appconfig.service.AppConfigMutationService;
import sciens.cyrodracs.appconfig.service.AppConfigTreeBuilder;
import sciens.cyrodracs.appconfig.web.AddNodeRequest;
import sciens.cyrodracs.appconfig.web.ChildValue;
import sciens.cyrodracs.appconfig.web.UpdateNodeRequest;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Separation S2c: entity type names are text, no longer an enum. A name the
 * {@link EntityTypeRegistry} does not know is still caught: at load
 * ({@code UNKNOWN_ENTITY_TYPE}, the value is ignored) and at write (refused
 * before anything is stored; a BAD_REQUEST error over GraphQL).
 */
@SpringBootTest
class EntityTypeNameCheckTest {

    private static final String UNKNOWN = "NO_SUCH_ENTITY";

    @Autowired AppConfigStore store;
    @Autowired AppConfigTreeBuilder treeBuilder;
    @Autowired AppConfigChangeService changes;
    @Autowired AppConfigMutationService mutations;
    @Autowired AppConfigObjectRepository objects;
    @Autowired AppConfigTypeRepository types;
    @Autowired TransactionTemplate tx;
    @Autowired ExecutionGraphQlService graphQl;

    private final List<Long> createdRoots = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        tx.executeWithoutResult(s -> createdRoots.forEach(id -> {
            if (objects.existsById(id)) mutations.deleteNode(id);
        }));
        createdRoots.clear();
        store.reload();
    }

    private Long rootId() {
        return store.getAppConfig().getId();
    }

    /** Adds a row outside the change service (simulates a broken DB) and returns its id. */
    private Long insertDirectly(Long parentId, String typeCode, String code, String enumValue) {
        return tx.execute(s -> {
            AppConfigObjectEntity row = new AppConfigObjectEntity();
            row.setType(types.findByCode(typeCode).orElseThrow());
            row.setCode(code);
            row.setEnumValue(enumValue);
            row.setParentObject(parentId == null ? null : objects.findById(parentId).orElseThrow());
            return objects.save(row).getId();
        });
    }

    private long rowCount() {
        return objects.count();
    }

    private ExecutionGraphQlResponse execute(String document) {
        var request = new DefaultExecutionGraphQlRequest(document, null, null, null, "etn1", Locale.ROOT);
        ExecutionGraphQlResponse response = graphQl.execute(request).block();
        assertNotNull(response);
        return response;
    }

    private static void assertBadRequestNaming(ExecutionGraphQlResponse response) {
        List<ResponseError> errors = response.getErrors();
        assertFalse(errors.isEmpty(), "an unknown name must be refused");
        assertEquals(ErrorType.BAD_REQUEST, errors.get(0).getErrorType(), errors.toString());
        assertTrue(errors.get(0).getMessage().contains(UNKNOWN), errors.toString());
    }

    // ── at load ─────────────────────────────────────────────────────

    @Test
    void unknownNamesAreReportedAtLoadAndIgnored() {
        Long form = insertDirectly(rootId(), "DataForm", "etnForm", null);
        createdRoots.add(form);
        insertDirectly(form, "DataFormEntityType", "etnForm_entity", UNKNOWN);
        Long provider = insertDirectly(rootId(), "EntityProvider", "etnProvider", null);
        createdRoots.add(provider);
        insertDirectly(provider, "EntityProviderEntityType", "etnProvider_entityType", UNKNOWN);
        Long renderer = insertDirectly(rootId(), "EntityRenderer", "etnRenderer", null);
        createdRoots.add(renderer);
        insertDirectly(renderer, "EntityRendererEntityType", "etnRenderer_entityType", UNKNOWN);

        AppConfigTreeBuilder.BuildResult result = treeBuilder.build();

        assertNotNull(result.config(), "the configuration still loads");
        assertNull(result.config().getDataForms().get("etnForm").getEntity());
        assertNull(result.config().getEntityProviders().get("etnProvider").getEntityType());
        assertNull(result.config().getEntityRenderers().get("etnRenderer").getEntityType());
        List<ConfigIssue> unknown = result.issues().stream()
                .filter(i -> i.code().equals("UNKNOWN_ENTITY_TYPE")).toList();
        assertEquals(3, unknown.size(), result.issues().toString());
        assertTrue(unknown.get(0).message().contains("'" + UNKNOWN + "'"), unknown.toString());
    }

    @Test
    void knownNamesLoadAsText() {
        assertEquals("CAMERA", store.getAppConfig().getDataForms().get("camera").getEntity());
        assertTrue(store.getIssues().stream().noneMatch(i -> i.code().equals("UNKNOWN_ENTITY_TYPE")),
                store.getIssues().toString());
    }

    // ── at write ────────────────────────────────────────────────────

    @Test
    void unknownNamesAreRefusedBeforeWriting() {
        changes.apply(() -> mutations.addNode(new AddNodeRequest(rootId(), "DataForm", "etnWriteForm", null)));
        Long form = store.getAppConfig().getDataForms().get("etnWriteForm").getId();
        createdRoots.add(form);
        long before = rowCount();

        assertThrows(UnknownEntityTypeException.class, () -> changes.apply(() -> mutations.addNode(
                new AddNodeRequest(form, "DataFormEntityType", "etnWriteForm_entity", UNKNOWN))));
        assertThrows(UnknownEntityTypeException.class, () -> changes.apply(() -> mutations.setChildValues(
                form, null, List.of(new ChildValue("DataFormEntityType", null, UNKNOWN)))));
        assertEquals(before, rowCount(), "nothing written");

        changes.apply(() -> mutations.setChildValues(form, null,
                List.of(new ChildValue("DataFormEntityType", null, "CAMERA"))));
        assertEquals("CAMERA", store.getAppConfig().getDataForms().get("etnWriteForm").getEntity());
        Long entityRow = store.getAppConfig().getDataForms().get("etnWriteForm").getEntityNodeId();
        assertThrows(UnknownEntityTypeException.class, () -> changes.apply(() -> mutations.updateNode(
                entityRow, new UpdateNodeRequest(null, UNKNOWN))));
        assertThrows(UnknownEntityTypeException.class, () -> changes.apply(() -> mutations.setChildValues(
                form, null, List.of(new ChildValue("DataFormEntityType", null, UNKNOWN)))));
        assertEquals("CAMERA", tx.execute(s -> objects.findById(entityRow).orElseThrow().getEnumValue()));
    }

    @Test
    void unknownNamesInGraphQlMutationsAreABadRequest() {
        long formId = store.getAppConfig().getDataForms().get("camera").getId();
        long providerId = store.getAppConfig().getEntityProviders().values().iterator().next().getId();
        long rendererId = store.getAppConfig().getEntityRenderers().values().iterator().next().getId();
        long before = rowCount();

        assertBadRequestNaming(execute("mutation { updateDataForm(input: {formId: " + formId
                + ", entity: \"" + UNKNOWN + "\"}) { id } }"));
        assertBadRequestNaming(execute("mutation { updateEntityProvider(input: {providerId: " + providerId
                + ", entityType: \"" + UNKNOWN + "\"}) { id } }"));
        assertBadRequestNaming(execute("mutation { updateEntityRenderer(input: {rendererId: " + rendererId
                + ", entityType: \"" + UNKNOWN + "\"}) { id } }"));

        assertEquals(before, rowCount(), "nothing written");
        assertEquals("CAMERA", store.getAppConfig().getDataForms().get("camera").getEntity());
    }

    // ── queries ─────────────────────────────────────────────────────

    @Test
    void bindingProposalsForAnUnknownNameAreABadRequest() {
        assertBadRequestNaming(execute("{ bindingProposals(entityType: \"" + UNKNOWN
                + "\", prefix: \"\") { entityLabel } }"));
        ExecutionGraphQlResponse known = execute("{ bindingProposals(entityType: \"CAMERA\", prefix: \"\") "
                + "{ entityLabel } }");
        assertTrue(known.getErrors().isEmpty(), known.getErrors().toString());
    }

    @Test
    @SuppressWarnings("unchecked")
    void enumValuesOfATextTypeAreEmpty() {
        ExecutionGraphQlResponse text = execute("{ appConfigTypeEnumValues(typeCode: \"DataFormEntityType\") }");
        assertTrue(text.getErrors().isEmpty(), text.getErrors().toString());
        assertEquals(List.of(), text.<Map<String, Object>>getData().get("appConfigTypeEnumValues"));
        ExecutionGraphQlResponse realEnum = execute("{ appConfigTypeEnumValues(typeCode: \"ViewNodeType\") }");
        assertTrue(realEnum.getErrors().isEmpty(), realEnum.getErrors().toString());
        assertFalse(((List<String>) realEnum.<Map<String, Object>>getData().get("appConfigTypeEnumValues")).isEmpty());
    }
}
