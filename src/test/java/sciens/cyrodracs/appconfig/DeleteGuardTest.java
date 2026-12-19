package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.service.GridDataService;
import sciens.cyrodracs.appconfig.service.ViewDataService;
import photracs.model.CameraLensMount2CameraProducer;
import photracs.model.CameraLensMount2CameraProducerRepository;
import photracs.model.CameraLensMountRepository;
import photracs.model.CameraProducer;
import photracs.model.CameraProducerRepository;
import photracs.model.CameraRepository;

import static org.junit.jupiter.api.Assertions.*;

/**
 * No delete path removes a row that other rows still reference, and the
 * refusal names them (framework phase B; decided in framework round 20,
 * B1 = A). Before, the list delete removed the referrers one level deep
 * and the GRID delete removed the row without any check.
 */
@SpringBootTest
class DeleteGuardTest {

    @Autowired ViewDataService viewData;
    @Autowired GridDataService gridData;
    @Autowired CameraProducerRepository producers;
    @Autowired CameraLensMountRepository mounts;
    @Autowired CameraLensMount2CameraProducerRepository mappings;
    @Autowired CameraRepository cameras;
    @Autowired TransactionTemplate tx;

    @Test
    void aReferencedProducerIsRefusedInTheListAndTheMessageNamesTheReferrers() {
        // Pentax (7): its mount K-mount (2) and its mappings 2 and 5
        long mountsBefore = mounts.count(), mappingsBefore = mappings.count();
        IllegalStateException ex = assertThrows(IllegalStateException.class,
                () -> viewData.delete("cameraProducers", 7L));
        assertEquals("Cannot delete CameraProducer 7: still referenced by "
                + "1 CameraLensMount (2) and 2 CameraLensMount2CameraProducer (2, 5).", ex.getMessage());
        assertTrue(producers.existsById(7L));
        assertEquals(mountsBefore, mounts.count(), "no mount deleted");
        assertEquals(mappingsBefore, mappings.count(), "no mapping deleted");
    }

    @Test
    void manyReferrersAreCountedAndOnlyTheFirstIdsShown() {
        // Nikon (3) has 351 cameras in the snapshot
        IllegalStateException ex = assertThrows(IllegalStateException.class,
                () -> viewData.delete("cameraProducers", 3L));
        assertTrue(ex.getMessage().matches(".*\\b351 Camera \\(\\d+(, \\d+){4}, …\\).*"), ex.getMessage());
    }

    @Test
    void aReferencedMappingIsRefusedInTheGrid() {
        // Mapping 7 (M42 / Chinon) is used by Chinon's 2 cameras
        long camerasBefore = cameras.count();
        IllegalStateException ex = assertThrows(IllegalStateException.class,
                () -> gridData.deleteGridEntity("cameraProducer", "lensMountMappings", 7L));
        assertTrue(ex.getMessage().startsWith("Cannot delete CameraLensMount2CameraProducer 7: still referenced by 2 Camera ("),
                ex.getMessage());
        assertTrue(mappings.existsById(7L));
        assertEquals(camerasBefore, cameras.count());
    }

    @Test
    void freeRowsAreDeletedOnBothPaths() {
        // a new producer with one mapping: the mapping is free, then the producer is
        Long[] ids = tx.execute(s -> {
            CameraProducer p = new CameraProducer(); // a role without company is enough here
            p = producers.save(p);
            CameraLensMount2CameraProducer m = new CameraLensMount2CameraProducer();
            m.setCameraProducer(p);
            m.setCameraLensMount(mounts.findBySourceKey("mount:m42").orElseThrow());
            m = mappings.save(m);
            return new Long[]{p.getId(), m.getId()};
        });
        assertThrows(IllegalStateException.class, () -> viewData.delete("cameraProducers", ids[0]),
                "still referenced by its mapping");

        gridData.deleteGridEntity("cameraProducer", "lensMountMappings", ids[1]);
        assertFalse(mappings.existsById(ids[1]));
        viewData.delete("cameraProducers", ids[0]);
        assertFalse(producers.existsById(ids[0]));
    }
}
