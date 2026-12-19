package photracs.model;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;

import static org.junit.jupiter.api.Assertions.*;

@SpringBootTest
class FujiLensMountInsertTest {

    @Autowired CameraProducerRepository producerRepo;
    @Autowired CameraLensMountRepository mountRepo;
    @Autowired CameraLensMount2CameraProducerRepository mappingRepo;

    @Test
    void insertsProducersAndMountsWithMappings() {
        // ── Producers and mounts of the snapshot, found by source key
        // (lens phase L3a: tests no longer create producers by name) ──
        CameraProducer fuji = producer("fujifilm");
        CameraProducer zeissIkon = producer("zeiss-ikon");
        CameraProducer pentax = producer("pentax");
        CameraProducer praktica = producer("kw-praktica");

        CameraLensMount m42 = mountRepo.findBySourceKey("mount:m42").orElseThrow();
        CameraLensMount kMount = mountRepo.findBySourceKey("mount:pentax-k").orElseThrow();

        // ── Mappings: which producer uses which mount ──
        // M42 — used by ZeissIkon (creator), Pentax, Praktica, Fuji
        findOrCreateMapping(m42, zeissIkon);
        findOrCreateMapping(m42, pentax);
        findOrCreateMapping(m42, praktica);
        findOrCreateMapping(m42, fuji);

        // K-mount — used by Pentax (creator)
        findOrCreateMapping(kMount, pentax);

        // ── Verify ──
        assertNotNull(fuji.getId());
        assertNotNull(m42.getId());
        assertNotNull(kMount.getId());
        assertEquals(zeissIkon.getId(), m42.getProducer().getId());
        assertEquals(pentax.getId(), kMount.getProducer().getId());
    }

    @Test
    void secondRunCreatesNoDuplicates() {
        long producerCountBefore = producerRepo.count();
        long mountCountBefore = mountRepo.count();
        long mappingCountBefore = mappingRepo.count();

        insertsProducersAndMountsWithMappings();

        assertEquals(producerCountBefore, producerRepo.count());
        assertEquals(mountCountBefore, mountRepo.count());
        assertEquals(mappingCountBefore, mappingRepo.count());
    }

    private CameraProducer producer(String makerId) {
        return producerRepo.findByCompanySourceKey("maker:" + makerId).orElseThrow();
    }

    private CameraLensMount2CameraProducer findOrCreateMapping(CameraLensMount mount,
                                                                CameraProducer producer) {
        return mappingRepo.findByCameraLensMountAndCameraProducer(mount, producer)
                .orElseGet(() -> {
                    CameraLensMount2CameraProducer mapping = new CameraLensMount2CameraProducer();
                    mapping.setCameraLensMount(mount);
                    mapping.setCameraProducer(producer);
                    return mappingRepo.save(mapping);
                });
    }
}
