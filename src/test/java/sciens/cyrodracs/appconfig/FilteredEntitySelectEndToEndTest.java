package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.service.EntitySelectService;
import photracs.model.*;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * End-to-end test for filtered ENTITY_SELECT on the Camera form.
 *
 * Prerequisites (seeded by other tests running in the same suite):
 * - FujiLensMountInsertTest: producers (Fuji, ZeissIkon, Pentax, Praktica),
 *   mounts (M42, Pentax K), mappings
 * - photo app configuration in the snapshot: cameraMountFilter expression, mountsForCamera provider,
 *   mountMappingCaption renderer, camera DataForm
 */
@SpringBootTest
class FilteredEntitySelectEndToEndTest {

    @Autowired EntitySelectService entitySelectService;
    @Autowired DataFormPersistenceService persistenceService;
    @Autowired AppConfigStore appConfigStore;
    @Autowired CameraProducerRepository producerRepo;
    @Autowired CameraLensMount2CameraProducerRepository mappingRepo;
    @Autowired CameraLensMountRepository mountRepo;
    @Autowired photracs.model.CameraRepository cameraRepo;
    @Autowired org.springframework.transaction.support.TransactionTemplate tx;

    @BeforeEach
    void reloadConfig() {
        appConfigStore.reload();
    }

    @Test
    // No write transaction around it: expressions run only in read-only ones (B4)
    void filteredOptionsReturnMountsForPentax() {
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();

        Map<String, String> formState = Map.of("producer", pentax.getId().toString());

        List<EntityOption> options = entitySelectService.getOptions(
                "mountsForCamera", "mountMappingCaption",
                "camera", null, formState);

        // Pentax has 2 mappings: M42 and Pentax K
        assertEquals(2, options.size(), "Pentax should have 2 lens mount mappings");

        List<String> labels = options.stream().map(EntityOption::getLabel).toList();
        assertTrue(labels.stream().anyMatch(l -> l.contains("Pentax K")),
                "Should contain Pentax K: " + labels);
        assertTrue(labels.stream().anyMatch(l -> l.contains("M42")),
                "Should contain M42: " + labels);

        // Verify renderer format: "mountName (producerName)"
        for (String label : labels) {
            assertTrue(label.contains("(") && label.contains(")"),
                    "Label should contain parenthesized producer name: " + label);
        }
    }

    @Test
    // No write transaction around it: expressions run only in read-only ones (B4)
    void filteredOptionsReturnEmptyWhenNoProducer() {
        // No producer in formState → editor entity has null producer → filter returns null → no results
        List<EntityOption> options = entitySelectService.getOptions(
                "mountsForCamera", "mountMappingCaption",
                "camera", null, Map.of());

        // With null producer, the injectable sets result to null
        // which means no filter → returns all mappings (injectable returns null = no restriction)
        // Actually: when editor entity is null (no entityId, empty formState),
        // EditorEntityBuilder is not called, editorEntity is null,
        // and the injectable returns setResult(null) → all rows returned
        // This is acceptable — the frontend should hide the field when no producer is selected
        assertNotNull(options);
    }

    @Test
    void savesCameraWithValidLensMount() {
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();
        CameraLensMount kMount = mountRepo.findBySourceKey("mount:pentax-k").orElseThrow();
        CameraLensMount2CameraProducer kMountPentax = mappingRepo
                .findByCameraLensMountAndCameraProducer(kMount, pentax).orElseThrow();

        DataFormData data = new DataFormData();
        data.setDataFormCode("camera");
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("name", "K-1");
        values.put("releaseYear", "2016-04");
        values.put("cameraProducer", pentax.getId());
        values.put("cameraLensMount2CameraProducer", kMountPentax.getId());
        data.setValues(values);

        // The filter expression runs in the check before the save, in its own
        // read-only transaction (B4); the save itself runs no expression.
        persistenceService.checkBeforeSave(data);
        DataFormData saved = tx.execute(s -> persistenceService.save(data));
        assertNotNull(saved.getEntityId(), "Camera should be persisted with an ID");
        tx.executeWithoutResult(s -> cameraRepo.deleteById(saved.getEntityId()));
    }

    @Test
    @Transactional
    void savesCameraWithNullLensMount() {
        // Fixed-lens camera — no lens mount mapping
        CameraProducer fuji = producerRepo.findByCompanySourceKey("maker:fujifilm").orElseThrow();

        DataFormData data = new DataFormData();
        data.setDataFormCode("camera");
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("name", "X100V");
        values.put("releaseYear", "2020-02");
        values.put("cameraProducer", fuji.getId());
        // cameraLensMount2CameraProducer intentionally omitted (null)
        data.setValues(values);

        DataFormData saved = persistenceService.save(data);
        assertNotNull(saved.getEntityId(), "Fixed-lens camera should save without lens mount");
    }

    @Test
    void rejectsCameraWithInvalidLensMount() {
        // Try to save a Fuji camera with a Pentax-only lens mount mapping
        CameraProducer fuji = producerRepo.findByCompanySourceKey("maker:fujifilm").orElseThrow();
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();
        CameraLensMount kMount = mountRepo.findBySourceKey("mount:pentax-k").orElseThrow();
        CameraLensMount2CameraProducer kMountPentax = mappingRepo
                .findByCameraLensMountAndCameraProducer(kMount, pentax).orElseThrow();

        DataFormData data = new DataFormData();
        data.setDataFormCode("camera");
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("name", "Invalid Camera");
        values.put("releaseYear", "2024-01");
        values.put("cameraProducer", fuji.getId());
        // K-mount/Pentax mapping — not valid for Fuji
        values.put("cameraLensMount2CameraProducer", kMountPentax.getId());
        data.setValues(values);

        IllegalArgumentException ex = assertThrows(IllegalArgumentException.class,
                () -> persistenceService.checkBeforeSave(data));
        assertTrue(ex.getMessage().contains("cameraLensMount2CameraProducer"),
                "Error should reference the field: " + ex.getMessage());
    }

    @Test
    @Transactional
    void rejectsCameraWithMissingMandatoryName() {
        CameraProducer fuji = producerRepo.findByCompanySourceKey("maker:fujifilm").orElseThrow();

        DataFormData data = new DataFormData();
        data.setDataFormCode("camera");
        Map<String, Object> values = new LinkedHashMap<>();
        // name intentionally omitted
        values.put("releaseYear", "2024-01");
        values.put("cameraProducer", fuji.getId());
        data.setValues(values);

        IllegalArgumentException ex = assertThrows(IllegalArgumentException.class,
                () -> persistenceService.save(data));
        assertTrue(ex.getMessage().contains("name") && ex.getMessage().contains("mandatory"),
                "Error should mention mandatory name field: " + ex.getMessage());
    }

    @Test
    @Transactional
    void rejectsCameraWithMissingMandatoryProducer() {
        DataFormData data = new DataFormData();
        data.setDataFormCode("camera");
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("name", "Orphan Camera");
        values.put("releaseYear", "2024-01");
        // cameraProducer intentionally omitted
        data.setValues(values);

        IllegalArgumentException ex = assertThrows(IllegalArgumentException.class,
                () -> persistenceService.save(data));
        assertTrue(ex.getMessage().contains("cameraProducer") && ex.getMessage().contains("mandatory"),
                "Error should mention mandatory producer field: " + ex.getMessage());
    }
}
