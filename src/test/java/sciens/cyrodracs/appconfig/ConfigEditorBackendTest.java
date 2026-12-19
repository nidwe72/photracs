package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectEntity;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectRepository;
import sciens.cyrodracs.appconfig.persistence.AppConfigTypeRepository;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService.ConfigChangeRejectedException;
import sciens.cyrodracs.appconfig.service.AppConfigMutationService;
import sciens.cyrodracs.appconfig.web.AddNodeRequest;
import sciens.cyrodracs.appconfig.web.ChildValue;
import sciens.cyrodracs.appconfig.web.UpdateNodeRequest;

import java.util.ArrayList;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/** Bug-fix plan B3: the backend side of the config editor. */
@SpringBootTest
class ConfigEditorBackendTest {

    @Autowired AppConfigStore store;
    @Autowired AppConfigChangeService changes;
    @Autowired AppConfigMutationService mutations;
    @Autowired AppConfigObjectRepository objects;
    @Autowired AppConfigTypeRepository types;
    @Autowired TransactionTemplate tx;

    private final List<Long> created = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        tx.executeWithoutResult(s -> created.forEach(id -> {
            if (objects.existsById(id)) mutations.deleteNode(id);
        }));
        created.clear();
        store.reload();
    }

    private Long root() { return store.getAppConfig().getId(); }

    private Long add(Long parent, String type, String code, String enumValue) {
        changes.apply(() -> mutations.addNode(new AddNodeRequest(parent, type, code, enumValue)));
        return childId(parent, type, code);
    }

    private Long childId(Long parent, String type, String code) {
        return tx.execute(s -> objects.findByParentObject(objects.findById(parent).orElseThrow()).stream()
                .filter(o -> type.equals(o.getType().getCode()) && (code == null || code.equals(o.getCode())))
                .map(AppConfigObjectEntity::getId).reduce((a, b) -> b).orElse(null));
    }

    private long countChildren(Long parent, String type) {
        return tx.execute(s -> objects.findByParentObject(objects.findById(parent).orElseThrow()).stream()
                .filter(o -> type.equals(o.getType().getCode())).count());
    }

    private Long view(String code) {
        Long id = add(root(), "ViewNode", code, null);
        created.add(id);
        return id;
    }

    @Test
    void setChildValuesCreatesUpdatesAndDeletes() {
        Long v = view("b3View");
        changes.apply(() -> mutations.setChildValues(v, null, List.of(
                new ChildValue("ViewNodeType", null, "ENTITY_LIST"),
                new ChildValue("ViewNodeLabel", "First", null))));
        ViewNode built = store.getAppConfig().getViewTree().get("b3View");
        assertEquals(ViewNodeType.ENTITY_LIST, built.getType());
        assertEquals("First", built.getLabel());

        changes.apply(() -> mutations.setChildValues(v, "b3ViewRenamed", List.of(
                new ChildValue("ViewNodeLabel", "Second", null))));
        built = store.getAppConfig().getViewTree().get("b3ViewRenamed");
        assertEquals("Second", built.getLabel());
        assertEquals(1, countChildren(v, "ViewNodeLabel"), "updated in place, no new row");

        changes.apply(() -> mutations.setChildValues(v, null, List.of(new ChildValue("ViewNodeLabel", null, null))));
        assertNull(store.getAppConfig().getViewTree().get("b3ViewRenamed").getLabel(), "cleared");
        assertEquals(0, countChildren(v, "ViewNodeLabel"));
    }

    @Test
    void setChildValuesRemovesOlderDuplicates() {
        Long v = view("b3Dup");
        Long col = add(v, "TableColumn", "b3col", null);
        tx.executeWithoutResult(s -> {
            for (String value : List.of("false", "true")) {
                AppConfigObjectEntity row = new AppConfigObjectEntity();
                row.setType(types.findByCode("TableColumnRestrictByVisibleRows").orElseThrow());
                row.setCode(value);
                row.setParentObject(objects.findById(col).orElseThrow());
                objects.save(row);
            }
        });
        store.reload();
        assertTrue(store.getIssues().stream().anyMatch(i -> i.code().equals("DUPLICATE_VALUE_ROW")
                && i.message().contains("b3col")), store.getIssues().toString());

        changes.apply(() -> mutations.setChildValues(col, null, List.of(
                new ChildValue("TableColumnRestrictByVisibleRows", "false", null))));
        assertEquals(1, countChildren(col, "TableColumnRestrictByVisibleRows"));
        assertFalse(store.getAppConfig().getViewTree().get("b3Dup").getTableColumns().get(0).isRestrictByVisibleRows());
        assertTrue(store.getIssues().stream().noneMatch(i -> i.message().contains("b3col")));
    }

    @Test
    void visibilityRuleCanBeSetChangedAndRemoved() {
        Long form = add(root(), "DataForm", "b3Form", null);
        created.add(form);
        Long el = add(form, "DataFormElement", "b3el", null);
        String expr = store.getAppConfig().getExpressions().keySet().iterator().next();

        changes.apply(() -> mutations.setChildValues(el, null, List.of(
                new ChildValue("VisibilityRule/VisibilityExpressionRef", expr, null))));
        assertEquals(expr, store.getAppConfig().getDataForms().get("b3Form").getElements().get("b3el")
                .getVisibilityRule().getExpressionRef());

        changes.apply(() -> mutations.setChildValues(el, null, List.of(
                new ChildValue("VisibilityRule/VisibilityExpressionRef", null, null))));
        assertNull(store.getAppConfig().getDataForms().get("b3Form").getElements().get("b3el").getVisibilityRule());
        assertEquals(0, countChildren(el, "VisibilityRule"));
    }

    @Test
    void wrongParentTypeIsRefused() {
        Long v = view("b3Parent");
        IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
                () -> changes.apply(() -> mutations.addNode(new AddNodeRequest(v, "DataFormElement", "x", null))));
        assertTrue(e.getMessage().contains("cannot be added under ViewNode"), e.getMessage());
        // nested views and filter groups are allowed
        assertNotNull(add(v, "ViewNode", "b3Child", null));
    }

    @Test
    void emptyCodeOfAnElementIsRefused() {
        Long v = view("b3Code");
        assertThrows(IllegalArgumentException.class,
                () -> changes.apply(() -> mutations.updateNode(v, new UpdateNodeRequest(" ", null))));
    }

    @Test
    void viewCodesAreUniqueAtEveryLevel() {
        Long v = view("b3Unique");
        assertThrows(ConfigChangeRejectedException.class,
                () -> changes.apply(() -> mutations.addNode(new AddNodeRequest(v, "ViewNode", "cameras", null))));
    }

    @Test
    void checkerReportsDanglingReferencesAndUnknownAttributes() {
        Long v = view("b3Check");
        changes.apply(() -> mutations.setChildValues(v, null, List.of(
                new ChildValue("ViewNodeType", null, "ENTITY_LIST"),
                new ChildValue("ViewNodeProviderRef", "noSuchProvider", null))));
        Long form = add(root(), "DataForm", "b3CheckForm", null);
        created.add(form);
        changes.apply(() -> mutations.setChildValues(form, null, List.of(
                new ChildValue("DataFormEntityType", null, "CAMERA"))));
        Long el = add(form, "DataFormElement", "b3bad", null);
        changes.apply(() -> mutations.setChildValues(el, null, List.of(
                new ChildValue("DataFormElementType", null, "INPUT_STRING"),
                new ChildValue("DataBinding", "producer.noSuchAttribute", null))));

        List<String> messages = store.getIssues().stream().map(ConfigIssue::message).toList();
        assertTrue(messages.stream().anyMatch(m -> m.contains("noSuchProvider") && m.contains("does not exist")), messages.toString());
        assertTrue(messages.stream().anyMatch(m -> m.contains("CameraProducer has no attribute 'noSuchAttribute'")), messages.toString());
    }

    @Test
    void viewWithoutTypeIsReported() {
        view("b3Untyped");
        assertTrue(store.getIssues().stream().anyMatch(i -> i.code().equals("VIEW_WITHOUT_TYPE")
                && i.message().contains("b3Untyped")));
    }
}
