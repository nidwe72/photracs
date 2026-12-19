package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import photracs.model.CameraLensMount;
import photracs.model.PhotoEquipmentCompanyRepository;
import photracs.model.CameraLensMount2CameraProducer;
import photracs.model.CameraLensMount2CameraProducerRepository;
import photracs.model.CameraLensMountRepository;
import photracs.model.CameraProducer;
import photracs.model.CameraProducerRepository;
import photracs.model.CameraRepository;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Saving a new record together with its pending child rows, as the form
 * does when "+" was used before the parent had an id (framework phase T:
 * today's behaviour, pinned before the parent–child step changes it).
 * Goes through {@link DataFormSaveService}, the path of the GraphQL save:
 * {@code checkBeforeSave}, then {@code saveWithChildren}.
 */
@SpringBootTest
class PendingChildrenSaveTest {

    @Autowired DataFormSaveService saveService;
    @Autowired PhotoEquipmentCompanyRepository companies;
    @Autowired CameraProducerRepository producers;
    @Autowired CameraLensMountRepository mounts;
    @Autowired CameraLensMount2CameraProducerRepository mappings;
    @Autowired CameraRepository cameras;
    @Autowired TransactionTemplate tx;

    private final String name = "pc-" + System.nanoTime();
    private final List<Long> createdProducers = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        tx.executeWithoutResult(s -> {
            for (Long id : createdProducers) {
                mappings.findAll().stream()
                        .filter(m -> m.getCameraProducer() != null && id.equals(m.getCameraProducer().getId()))
                        .forEach(mappings::delete);
                mappings.findAll().stream()
                        .filter(m -> m.getCameraLensMount() != null && m.getCameraLensMount().getProducer() != null
                                && id.equals(m.getCameraLensMount().getProducer().getId()))
                        .forEach(mappings::delete);
                mounts.findAll().stream()
                        .filter(m -> m.getProducer() != null && id.equals(m.getProducer().getId()))
                        .forEach(mounts::delete);
                producers.deleteById(id);
            }
        });
    }

    private static DataFormData form(String code, Map<String, Object> values, PendingChild... children) {
        DataFormData d = new DataFormData();
        d.setDataFormCode(code);
        d.setValues(new LinkedHashMap<>(values));
        d.setPendingChildren(new ArrayList<>(List.of(children)));
        return d;
    }

    private static PendingChild child(String form, String table, Map<String, Object> values,
                                      PendingChild... children) {
        PendingChild c = new PendingChild();
        c.setDataFormCode(form);
        c.setSourceElementCode(table);
        c.setValues(new LinkedHashMap<>(values));
        c.setPendingChildren(new ArrayList<>(List.of(children)));
        return c;
    }

    /** A company without a camera role in the snapshot: new producers are its role. */
    private long agilux() {
        return companies.findBySourceKey("maker:agilux").orElseThrow().getId();
    }

    private long mountId(String sourceKey) {
        return mounts.findBySourceKey(sourceKey).orElseThrow().getId();
    }

    private List<String> mountsOf(long producerId) {
        return tx.execute(s -> mappings.findAll().stream()
                .filter(m -> producerId == m.getCameraProducer().getId())
                .map(m -> m.getCameraLensMount().getName())
                .sorted().toList());
    }

    @Test
    void aNewProducerIsSavedWithBothPendingMappings() {
        long agilux = agilux();
        DataFormData saved = saveService.save(form("cameraProducer", Map.of("company", agilux),
                child("lensMountMappingForm", "lensMountMappings", Map.of("cameraLensMount", mountId("mount:m42"))),
                child("lensMountMappingForm", "lensMountMappings", Map.of("cameraLensMount", mountId("mount:pentax-k")))));
        assertNotNull(saved.getEntityId());
        createdProducers.add(saved.getEntityId());
        Long companyId = tx.execute(x -> producers.findById(saved.getEntityId()).orElseThrow().getCompany().getId());
        assertEquals(agilux, companyId.longValue(), "the new producer is Agilux's camera role");
        assertEquals(List.of("M42", "Pentax K"), mountsOf(saved.getEntityId()),
                "both children got the new producer through the table's parentReference");
    }

    @Test
    void nestedPendingChildrenGetTheIdOfTheirOwnParent() {
        // producer → new mount (table e2eOwnMounts, parentReference
        // "producer") → mapping of that mount to Nikon (table
        // e2eMountMappings, parentReference "cameraLensMount"); test forms
        long nikon = producers.findByCompanySourceKey("maker:nikon").orElseThrow().getId();
        String mountName = name + "-mount";
        DataFormData saved = saveService.save(form("e2eParentForm", Map.of("e2eProducerCompany", agilux()),
                child("e2eMountForm", "e2eOwnMounts", Map.of("e2eMountName", mountName),
                        child("e2eMappingForm", "e2eMountMappings", Map.of("e2eOwner", nikon)))));
        createdProducers.add(saved.getEntityId());

        tx.executeWithoutResult(s -> {
            // the mount this test created, found by its unique test name
            CameraLensMount mount = mounts.findByName(mountName).orElseThrow();
            assertEquals(saved.getEntityId(), mount.getProducer().getId(), "the mount belongs to the new producer");
            List<CameraLensMount2CameraProducer> ofMount = mappings.findAll().stream()
                    .filter(m -> mount.getId().equals(m.getCameraLensMount().getId())).toList();
            assertEquals(1, ofMount.size());
            assertEquals(nikon, ofMount.get(0).getCameraProducer().getId());
        });
    }

    @Test
    void checkBeforeSaveTestsPendingChildrenAgainstTheUnsavedParentAndWritesNothing() {
        // A pending camera of the new producer selects Pentax's K-mount
        // mapping: the camera form's filter (cameraMountFilter) only allows
        // mappings of the camera's producer, here the new one, which has none.
        CameraProducer pentax = producers.findByCompanySourceKey("maker:pentax").orElseThrow();
        CameraLensMount kMount = mounts.findBySourceKey("mount:pentax-k").orElseThrow();
        long kMountPentax = mappings.findByCameraLensMountAndCameraProducer(kMount, pentax).orElseThrow().getId();
        long producersBefore = producers.count();
        long camerasBefore = cameras.count();

        DataFormData data = form("e2eParentForm", Map.of("e2eProducerCompany", agilux()),
                child("camera", "e2eCamerasOfProducer", Map.of("name", name + "-camera", "releaseYear", "2024-01",
                        "cameraLensMount2CameraProducer", kMountPentax)));
        IllegalArgumentException ex = assertThrows(IllegalArgumentException.class, () -> saveService.save(data));
        assertTrue(ex.getMessage().contains("cameraLensMount2CameraProducer"), ex.getMessage());
        assertEquals(producersBefore, producers.count(), "the parent was not saved");
        assertEquals(camerasBefore, cameras.count(), "the child was not saved");
    }
}
