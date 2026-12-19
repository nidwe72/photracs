package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectRepository;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService;
import sciens.cyrodracs.appconfig.service.AppConfigMutationService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.GridDataService;
import sciens.cyrodracs.appconfig.web.AddNodeRequest;
import sciens.cyrodracs.appconfig.web.ChildValue;
import photracs.model.CameraLensMount2CameraProducer;
import photracs.model.PhotoEquipmentCompanyRepository;
import photracs.model.CameraLensMount2CameraProducerRepository;
import photracs.model.CameraProducerRepository;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

import static org.junit.jupiter.api.Assertions.*;

/**
 * A table by {@code parentReference} (`gridElement.md` G9; framework phase
 * G9b1), on the test forms e2eParentForm / e2eMappingForm of test-config.sql.
 * Snapshot data: producer 7 (Pentax) has the mappings 2 and 5; mapping 7
 * has the cameras 484 and 485; 501 cameras have no mapping.
 */
@SpringBootTest
class ParentReferenceTest {

    @Autowired GridDataService grids;
    @Autowired DataFormSaveService saveService;
    @Autowired CameraLensMount2CameraProducerRepository mappings;
    @Autowired CameraProducerRepository producers;
    @Autowired PhotoEquipmentCompanyRepository companies;
    @Autowired AppConfigStore store;
    @Autowired AppConfigChangeService changes;
    @Autowired AppConfigMutationService mutations;
    @Autowired AppConfigObjectRepository objects;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
        store.reload();
    }

    private Set<Object> rowIds(String form, String grid, Long parentId) {
        GridDataService.GridPagedResult result = grids.getGridData(form, grid, parentId, Map.of(), 0, 50);
        assertEquals(result.items().size(), result.totalCount());
        return result.items().stream().map(r -> r.get("id")).collect(Collectors.toSet());
    }

    @Test
    void theTableShowsOnlyTheEditedRecordsChildren() {
        assertEquals(Set.of(2L, 5L), rowIds("e2eParentForm", "e2eMounts", 7L));
        assertEquals(Set.of(), rowIds("e2eParentForm", "e2eMounts", 4L)); // Minolta: none
    }

    @Test
    void anUnsavedRecordHasNoRows() {
        GridDataService.GridPagedResult result = grids.getGridData("e2eParentForm", "e2eMounts", null, Map.of(), 0, 50);
        assertEquals(0, result.totalCount());
        assertTrue(result.items().isEmpty());
    }

    @Test
    void aNullableReferenceNeverShowsRecordsWithoutOne() {
        assertEquals(Set.of(484L, 485L), rowIds("e2eMappingForm", "e2eCameras", 7L));
        // Before: an unsaved mapping would have matched the 501 cameras without one
        assertEquals(Set.of(), rowIds("e2eMappingForm", "e2eCameras", null));
    }

    private long deleteAfterwards(DataFormData saved) {
        long id = saved.getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> mappings.deleteById(id)));
        return id;
    }

    private Long producerOf(long mappingId) {
        return tx.execute(s -> {
            CameraLensMount2CameraProducer m = mappings.findById(mappingId).orElseThrow();
            return m.getCameraProducer() == null ? null : m.getCameraProducer().getId();
        });
    }

    @Test
    void aNewRowGetsItsParentFromTheServerAndAForgedValueIsIgnored() {
        DataFormData data = new DataFormData();
        data.setDataFormCode("e2eMappingForm");
        // e2eOwner names producer 8: forged, the table belongs to producer 5
        data.setValues(new LinkedHashMap<>(Map.of("e2eMount", 2, "e2eOwner", 8)));
        data.setParent(new ParentLink("e2eParentForm", "e2eMounts", 5L));
        long id = deleteAfterwards(saveService.save(data));
        assertEquals(5L, producerOf(id));
    }

    @Test
    void pendingRowsGetTheNewParent() {
        DataFormData data = new DataFormData();
        data.setDataFormCode("e2eParentForm");
        data.setValues(new LinkedHashMap<>(Map.of("e2eProducerCompany", companies.findBySourceKey("maker:agilux").orElseThrow().getId())));
        PendingChild child = new PendingChild();
        child.setDataFormCode("e2eMappingForm");
        child.setSourceElementCode("e2eMounts");
        child.setValues(new LinkedHashMap<>(Map.of("e2eMount", 1, "e2eOwner", 6)));
        data.setPendingChildren(new ArrayList<>(List.of(child)));

        DataFormData saved = saveService.save(data);
        long producer = saved.getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> {
            mappings.findAll().stream()
                    .filter(m -> m.getCameraProducer() != null && m.getCameraProducer().getId() == producer)
                    .forEach(mappings::delete);
            producers.deleteById(producer);
        }));
        assertEquals(1, rowIds("e2eParentForm", "e2eMounts", producer).size());
    }

    // ── configuration checks ──────────────────────────────────────

    private boolean hasIssue(String code) {
        return store.getIssues().stream().anyMatch(i -> i.code().equals(code));
    }

    private void parentReference(String value) {
        changes.apply(() -> mutations.setChildValues(100220L, null,
                List.of(new ChildValue("ParentReference", value, null))));
        undo.add(() -> changes.apply(() -> mutations.setChildValues(100220L, null,
                List.of(new ChildValue("ParentReference", "cameraProducer", null)))));
    }

    @Test
    void theTestConfigurationHasNoParentReferenceFindings() {
        assertTrue(store.getIssues().stream().noneMatch(i -> i.code().startsWith("PARENT_REFERENCE")
                || i.message().contains("parent reference")), store.getIssues().toString());
    }

    @Test
    void aReferenceToAnotherTypeIsAWarning() {
        parentReference("cameraLensMount");
        assertTrue(hasIssue("PARENT_REFERENCE_WRONG_TYPE"));
    }

    @Test
    void anUnknownReferenceIsAWarning() {
        parentReference("nope");
        assertTrue(store.getIssues().stream().anyMatch(i -> i.code().equals("UNKNOWN_ATTRIBUTE")
                && i.message().contains("parent reference")));
    }

    @Test
    void aDottedReferenceWithPlusIsAWarning() {
        parentReference("cameraLensMount.producer");
        assertTrue(hasIssue("PARENT_REFERENCE_DOTTED_WITH_ADD"));
        assertFalse(hasIssue("PARENT_REFERENCE_WRONG_TYPE"));
    }

    @Test
    void aBindingOnTheParentReferenceIsHinted() {
        changes.apply(() -> mutations.addNode(new AddNodeRequest(100220L, "ContextBinding", "prBinding", null)));
        long binding = tx.execute(s -> objects.findAll().stream()
                .filter(o -> "prBinding".equals(o.getCode())).findFirst().orElseThrow().getId());
        undo.add(() -> changes.apply(() -> mutations.deleteNode(binding)));
        changes.apply(() -> mutations.setChildValues(binding, null, List.of(
                new ChildValue("ContextBindingTarget", "e2eOwner", null),
                new ChildValue("ContextBindingSource", "ENTITY", null))));
        assertTrue(hasIssue("PARENT_REFERENCE_ALSO_BOUND"));
        // A binding from ENTITY no longer does anything (G9b2)
        assertTrue(hasIssue("CONTEXT_BINDING_ENTITY_UNUSED"));
    }

    @Test
    void aPendingRowOfATableWithoutParentReferenceIsRefusedBeforeAnythingIsSaved() {
        parentReference("");
        long before = mappings.count();
        long producersBefore = producers.count();
        DataFormData data = new DataFormData();
        data.setDataFormCode("e2eParentForm");
        data.setValues(new LinkedHashMap<>(Map.of("e2eProducerCompany", companies.findBySourceKey("maker:agilux").orElseThrow().getId())));
        PendingChild child = new PendingChild();
        child.setDataFormCode("e2eMappingForm");
        child.setSourceElementCode("e2eMounts");
        child.setValues(new LinkedHashMap<>(Map.of("e2eMount", 1)));
        data.setPendingChildren(new ArrayList<>(List.of(child)));
        IllegalArgumentException ex = assertThrows(IllegalArgumentException.class, () -> saveService.save(data));
        assertTrue(ex.getMessage().contains("has no parent reference"), ex.getMessage());
        assertEquals(before, mappings.count());
        assertEquals(producersBefore, producers.count());
    }
}
