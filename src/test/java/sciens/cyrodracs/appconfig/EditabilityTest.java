package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectRepository;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService;
import sciens.cyrodracs.appconfig.service.AppConfigMutationService;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.web.AddNodeRequest;
import sciens.cyrodracs.appconfig.web.ChildValue;
import photracs.model.CameraProducerRepository;
import photracs.model.CameraRepository;

import java.time.YearMonth;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Editability (F1) on the test form e2eFields (test-config.sql): element
 * e2eName (100010) and the dotted e2eProducerFounded (100040,
 * producer.company.foundedYear). Camera 1 (Mamiya), producer 2 (Ernemann),
 * company founded 1889.
 */
@SpringBootTest
class EditabilityTest {

    @Autowired AppConfigStore store;
    @Autowired AppConfigChangeService changes;
    @Autowired AppConfigMutationService mutations;
    @Autowired AppConfigObjectRepository objects;
    @Autowired DataFormPersistenceService persistence;
    @Autowired CameraRepository cameras;
    @Autowired CameraProducerRepository producers;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        undo.forEach(Runnable::run);
        undo.clear();
        store.reload();
    }

    private DataFormElement element(String code) {
        return store.getAppConfig().getDataForms().get("e2eFields").getElements().get(code);
    }

    private void setChild(long nodeId, String typeCode, String value) {
        changes.apply(() -> mutations.setChildValues(nodeId, null, List.of(new ChildValue(typeCode, value, null))));
    }

    @Test
    void storedEditableRowsKeepTheFormerBehaviour() {
        assertTrue(element("e2eName").isEditable());
        assertFalse(element("e2eProducerFounded").isEditable(), "dotted bindings stay read-only");
        assertFalse(element("e2eProducerFounded").canWrite());
        assertTrue(store.getAppConfig().getDataForms().get("camera").getElements().get("name").isEditable());
    }

    @Test
    void aNewElementStartsAsNotEditable() {
        changes.apply(() -> mutations.addNode(new AddNodeRequest(100000L, "DataFormElement", "f1New", null)));
        undo.add(() -> tx.executeWithoutResult(s -> objects.findAll().stream()
                .filter(o -> "f1New".equals(o.getCode())).forEach(o -> mutations.deleteNode(o.getId()))));
        DataFormElement created = element("f1New");
        assertNotNull(created.getEditableNodeId(), "the value is stored, not derived");
        assertFalse(created.isEditable());
    }

    @Test
    void anEditableDottedFieldWritesThroughToTheRelatedRecord() {
        setChild(100040L, "Editable", "true");
        undo.add(() -> setChild(100040L, "Editable", "false"));

        Map<String, Object> values = new LinkedHashMap<>();
        values.put("e2eName", cameras.findById(1L).orElseThrow().getName());
        values.put("e2eProducer", 2L);
        values.put("e2eProducerFounded", "1890");
        DataFormData data = new DataFormData();
        data.setDataFormCode("e2eFields");
        data.setEntityId(1L);
        data.setValues(values);

        tx.executeWithoutResult(status -> {
            persistence.save(data);
            assertEquals(1890, producers.findById(2L).orElseThrow().getCompany().getFoundedYear());
            status.setRollbackOnly(); // keep the test data unchanged
        });
        assertEquals(1889, producers.findById(2L).orElseThrow().getCompany().getFoundedYear());
    }

    @Test
    void anEditabilityRuleDecidesPerRecordAndDropsTheValue() {
        long root = store.getAppConfig().getId();
        changes.apply(() -> {
            mutations.addNode(new AddNodeRequest(root, "Expression", "f1NeverEditable", null));
            long id = objects.findAll().stream().filter(o -> "f1NeverEditable".equals(o.getCode()))
                    .findFirst().orElseThrow().getId();
            mutations.setChildValues(id, null, List.of(
                    new ChildValue("ExpressionType", null, "INJECTABLE_SNIPPET"),
                    new ChildValue("InjectableBaseClass", null, "BOOLEAN_VALUE"),
                    new ChildValue("ExpressionBody", "setResult(false);", null)));
            mutations.setChildValues(100010L, null, List.of(
                    new ChildValue("EditabilityRule/EditabilityExpressionRef", "f1NeverEditable", null)));
        });
        undo.add(() -> changes.apply(() -> {
            mutations.setChildValues(100010L, null, List.of(
                    new ChildValue("EditabilityRule/EditabilityExpressionRef", null, null)));
            objects.findAll().stream().filter(o -> "f1NeverEditable".equals(o.getCode()))
                    .forEach(o -> mutations.deleteNode(o.getId()));
        }));

        assertTrue(element("e2eName").canWrite(), "with a rule the check decides");
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("e2eName", "renamed by F1 test");
        DataFormData data = new DataFormData();
        data.setDataFormCode("e2eFields");
        data.setEntityId(1L);
        data.setValues(values);
        persistence.checkBeforeSave(data);
        assertFalse(data.getValues().containsKey("e2eName"), "the rule said no: the value is dropped");
    }

    @Test
    void aFormWithoutEditableFieldGetsAHint() {
        changes.apply(() -> mutations.addNode(new AddNodeRequest(store.getAppConfig().getId(), "DataForm", "f1ShowOnly", null)));
        long form = objects.findAll().stream().filter(o -> "f1ShowOnly".equals(o.getCode())).findFirst().orElseThrow().getId();
        undo.add(() -> changes.apply(() -> mutations.deleteNode(form)));
        changes.apply(() -> mutations.addNode(new AddNodeRequest(form, "DataFormElement", "shown", null)));
        assertTrue(store.getIssues().stream().anyMatch(i -> i.code().equals("FORM_WITHOUT_EDITABLE_FIELD")
                && i.message().contains("f1ShowOnly")));
    }
}
