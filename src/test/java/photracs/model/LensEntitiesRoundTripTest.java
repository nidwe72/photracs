package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The lens entities of phase L1 (lenses.md L3) against the schema of
 * migration V0007: a company with a name and both roles, a model and a lens
 * with every new field and enum are saved, read back from the database and
 * rolled back. Enums are stored by name (EnumType.STRING).
 */
@SpringBootTest
@Transactional
class LensEntitiesRoundTripTest {

    @Autowired EntityManager em;
    @Autowired CameraLensMountRepository mounts;
    @Autowired CameraProducerRepository producers;

    @Test
    void aLensWithItsModelProducerAndCompanySurvivesARoundTrip() {
        PhotoEquipmentCompany company = new PhotoEquipmentCompany();
        company.setName("Test Optik");
        company.setFullName("Test Optik (Testwerk)");
        company.setFoundedYear(1919);
        company.setSourceKey("maker:test-optik");
        em.persist(company);

        CompanyName name = new CompanyName();
        name.setCompany(company);
        name.setName("Testwerk K.K.");
        name.setFromYear(1919);
        name.setToYear(1946);
        em.persist(name);

        CameraLensProducer lensProducer = new CameraLensProducer();
        lensProducer.setCompany(company);
        lensProducer.setFromYear(1932);
        em.persist(lensProducer);

        CameraLensMount mount = mounts.findAll().get(0);
        mount.setKind(CameraLensMountKind.BAYONET);
        mount.setFlangeMm(46.5);
        mount.setFromYear(1959);
        mount.setSourceKey("mount:test-bayonet");

        CameraProducer cameraRole = producers.findAll().get(0);
        cameraRole.setCompany(company);
        cameraRole.setFromYear(1948);

        CameraLensModel model = new CameraLensModel();
        model.setProducer(lensProducer);
        model.setName("Test-Nikkor 50");
        model.setKind(CameraLensKind.NORMAL);
        model.setNote("Focal: ca. 50");
        model.setMilestone(true);
        model.setFromEarliest(1961);
        model.setFromLatest(1962);
        model.setFromCirca(true);
        model.setToEarliest(1976);
        model.setToLatest(1977);
        model.setDatingCertainty(Certainty.PROBABLE);
        model.setDatingReason("catalogue 1962, price list 1977");
        model.setSourceKey("lens:test-50");
        em.persist(model);

        CameraLensVersion version = new CameraLensVersion();
        version.setModel(model);
        version.setName("II");
        version.setNote("built-in hood");
        version.setFromEarliest(1964);
        version.setFromLatest(1965);
        version.setToOngoing(true);
        version.setDatingCertainty(Certainty.SURE);
        version.setDatingReason("price list 1965");
        version.setSourceKey("lens:test-50/v2");
        em.persist(version);

        CameraLensMountGeneration generation = new CameraLensMountGeneration();
        generation.setMount(mount);
        generation.setName("AI-S");
        generation.setFromYear(1981);
        generation.setSourceKey("test-bayonet#ai-s");
        em.persist(generation);

        CameraLens lens = new CameraLens();
        lens.setMount(mount);
        lens.setVersion(version);
        lens.setGeneration(generation);
        lens.setNameAddition("Testausgabe");
        lens.setFocalKind(FocalKind.VARIOFOCAL);
        lens.setFocalMin(35.0);
        lens.setFocalMax(70.0);
        lens.setLargestApertureWide(3.5);
        lens.setLargestApertureTele(4.5);
        lens.setMountCertainty(Certainty.PROBABLE);
        lens.setSourceKey("lens:test-50@test-bayonet");
        em.persist(lens);

        em.flush();
        em.clear();

        CameraLens back = em.find(CameraLens.class, lens.getId());
        assertEquals(Certainty.PROBABLE, back.getMountCertainty());
        assertEquals("lens:test-50@test-bayonet", back.getSourceKey());
        assertEquals("Testausgabe", back.getNameAddition());
        assertEquals(FocalKind.VARIOFOCAL, back.getFocalKind());
        assertEquals(35.0, back.getFocalMin());
        assertEquals(70.0, back.getFocalMax());
        assertEquals(3.5, back.getLargestApertureWide());
        assertEquals(4.5, back.getLargestApertureTele());
        CameraLensVersion v = back.getVersion();
        assertEquals(model.getId(), v.getModel().getId(), "the model only through the version (A3c-2, V0035)");
        assertEquals("II", v.getName());
        assertEquals("built-in hood", v.getNote());
        assertEquals(1964, v.getFromEarliest());
        assertEquals(1965, v.getFromLatest());
        assertFalse(v.getFromCirca());
        assertNull(v.getToEarliest());
        assertTrue(v.getToOngoing());
        assertEquals(Certainty.SURE, v.getDatingCertainty());
        assertEquals("price list 1965", v.getDatingReason());
        assertEquals("lens:test-50/v2", v.getSourceKey());
        CameraLensMountGeneration g = back.getGeneration();
        assertEquals(back.getMount().getId(), g.getMount().getId());
        assertEquals("AI-S", g.getName());
        assertEquals(1981, g.getFromYear());
        assertNull(g.getToYear());
        assertEquals("test-bayonet#ai-s", g.getSourceKey());
        assertEquals(CameraLensMountKind.BAYONET, back.getMount().getKind());
        assertEquals(46.5, back.getMount().getFlangeMm());
        assertEquals("mount:test-bayonet", back.getMount().getSourceKey());

        CameraLensModel m = back.getVersion().getModel();
        assertEquals("Test-Nikkor 50", m.getName());
        assertEquals(CameraLensKind.NORMAL, m.getKind());
        assertEquals("Focal: ca. 50", m.getNote());
        assertTrue(m.getMilestone());
        assertEquals(1961, m.getFromEarliest());
        assertEquals(1962, m.getFromLatest());
        assertTrue(m.getFromCirca());
        assertEquals(1976, m.getToEarliest());
        assertEquals(1977, m.getToLatest());
        assertFalse(m.getToOngoing());
        assertEquals(Certainty.PROBABLE, m.getDatingCertainty());
        assertEquals("catalogue 1962, price list 1977", m.getDatingReason());
        assertEquals("Test Optik (Testwerk)", m.getProducer().getCompany().getFullName());
        assertEquals(1932, m.getProducer().getFromYear());

        CameraProducer role = em.find(CameraProducer.class, cameraRole.getId());
        assertEquals(company.getId(), role.getCompany().getId());
        assertEquals(1948, role.getFromYear());

        assertEquals("Testwerk K.K.", em.find(CompanyName.class, name.getId()).getName());

        // Enums are stored by name (EnumValuesService needs that)
        assertEquals("PROBABLE", em.createNativeQuery(
                "select mount_certainty from camera_lens where id = " + lens.getId()).getSingleResult());
        assertEquals("NORMAL", em.createNativeQuery(
                "select kind from camera_lens_model where id = " + model.getId()).getSingleResult());
        assertEquals("PROBABLE", em.createNativeQuery(
                "select dating_certainty from camera_lens_model where id = " + model.getId()).getSingleResult());
        assertEquals("SURE", em.createNativeQuery(
                "select dating_certainty from camera_lens_version where id = " + version.getId()).getSingleResult());
    }

    /**
     * The lens key (V0032, phase A3b-1; decisions VK, KF, UA, KN): one lens
     * per version, mount, generation, focal and application area; an empty
     * focal counts as one value (index on the generated column
     * {@code focal_key = ifnull(focal_min,-1)}, FK2).
     */
    @Test
    void oneLensPerVersionMountGenerationFocalAndArea() {
        CameraLensModel model = new CameraLensModel();
        model.setName("Twice");
        em.persist(model);
        CameraLensMount mount = mounts.findAll().get(0);
        CameraLensVersion version = new CameraLensVersion();
        version.setModel(model);
        em.persist(version);
        CameraLensMountGeneration generation = em.createQuery(
                "select g from CameraLensMountGeneration g where g.mount = :m", CameraLensMountGeneration.class)
                .setParameter("m", mount).getResultList().get(0);
        java.util.function.Function<Double, CameraLens> lens = focal -> {
            CameraLens l = new CameraLens();
            l.setMount(mount);
            l.setVersion(version);
            l.setGeneration(generation);
            l.setFocalMin(focal);
            l.setFocalKind(FocalKind.UNIFOCAL);   // NOT NULL since V0038 (review F2)
            return l;
        };
        em.persist(lens.apply(null));
        em.persist(lens.apply(50.0));
        em.persist(lens.apply(85.0));     // another focal: another lens
        CameraLens otherArea = lens.apply(50.0);
        otherArea.setApplicationArea(ApplicationArea.ENLARGER);
        em.persist(otherArea);            // another area: another lens
        em.flush();
        // Identity ids: the insert happens at persist
        for (Double focal : new Double[]{null, 50.0}) {
            RuntimeException e = assertThrows(RuntimeException.class, () -> {
                em.persist(lens.apply(focal));
                em.flush();
            }, "a second lens with focal " + focal);
            assertTrue(String.valueOf(e.getMessage()).contains("camera_lens.generation_id, camera_lens.focal_key"),
                    "unique index uk_camera_lens_key on focal_key (V0032, FK2): " + e.getMessage());
        }
    }
}
