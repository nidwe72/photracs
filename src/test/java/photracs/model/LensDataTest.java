package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The lens data of migration V0009 in the test database (lens phase L2;
 * lenses.md L5, L16): the counts the spec expects, three sample lenses, a
 * lens without mount, and no Fuji lens (L5.6).
 */
@SpringBootTest
@Transactional
class LensDataTest {

    @Autowired EntityManager em;

    private long count(String jpql) {
        return em.createQuery(jpql, Long.class).getSingleResult();
    }

    /** Element and group count of the model's one own construction (NH). */
    private List<Integer> ownCounts(CameraLensModel m) {
        CameraLensConstruction c = em.createQuery("select l.construction from CameraLensModelConstruction l"
                + " where l.model = :m and l.kind = photracs.model.CameraLensModelConstructionKind.OWN_DESIGN",
                CameraLensConstruction.class).setParameter("m", m).getSingleResult();
        return List.of(c.getElementCount(), c.getGroupCount());
    }

    private CameraLens lens(String sourceKey) {
        List<CameraLens> found = em.createQuery("select l from CameraLens l where l.sourceKey = :k", CameraLens.class)
                .setParameter("k", sourceKey).getResultList();
        assertEquals(1, found.size(), sourceKey);
        return found.get(0);
    }

    @Test
    void theCountsMatchTheSpec() {
        assertEquals(454, count("select count(c) from PhotoEquipmentCompany c"), "+ 5 of the export v2 (B6b, V0054); 325 + the company \"unknown\" (V0036, USP) + 123 new companies (B6, V0049)");
        assertEquals(867, count("select count(n) from CompanyName n"), "+ 6 (B6b, V0054); 581 + the name of the company \"unknown\" (V0036) + 279 names of the new companies (B6, V0049)");
        assertEquals(322, count("select count(p) from CameraLensProducer p"), "+ Fujifilm's lens-producer role (B1, V0042)");
        assertEquals(130, count("select count(m) from CameraLensMount m"), "4 existing + 125 new, minus X-Mount, Cine, Enlarger, Projection (V0024), + 5 Fuji mounts (B2, V0045)");
        assertEquals(130, count("select count(m) from CameraLensMount m where m.sourceKey is not null"), "every mount (V0024, V0045)");
        assertEquals(7999, count("select count(m) from CameraLensModel m"), "+ the 210 new models of B1 (V0042)");
        assertEquals(14049, count("select count(l) from CameraLens l"), "11,296 (minus the 15 Rollei duplicates, V0024) + 2,753 new lenses of B3 (V0051)");
        assertEquals(0, count("select count(l) from CameraLens l where l.mount is null"), "all on the Unknown mount (V0024)");
        assertEquals(0, count("select count(p) from CameraProducer p where p.company is null"));
    }

    @Test
    void sampleLenses() {
        CameraLens nikkor = lens("lens:af-nikkor-50mm-f1.4-1986/v1@nikon-f#af");
        assertEquals("Nikon F", nikkor.getMount().getName(), "the existing F-Mount, renamed in V0011");
        assertEquals(Certainty.SURE, nikkor.getMountCertainty(), "CERTAIN before V0026");
        CameraLensModel m = nikkor.getVersion().getModel();
        assertEquals("AF Nikkor 50 mm f/1.4", m.getName());
        assertEquals(CameraLensKind.NORMAL, m.getKind());
        assertEquals(1986, m.getFromEarliest(), "year 1986 until V0029 (A2d)");
        assertEquals(1986, m.getFromLatest());
        assertEquals(Certainty.SURE, m.getDatingCertainty(), "not doubtful until V0029");
        // the counts 7/6 (V0018) live on the model's own construction since B8 (NH, V0056 / V0058)
        assertEquals(List.of(7, 6), ownCounts(m));
        // focal on the lens since V0032, the model's fields dropped in V0034 (A3c-1)
        assertEquals(FocalKind.UNIFOCAL, nikkor.getFocalKind());
        assertEquals(50.0, nikkor.getFocalMin());
        assertNull(nikkor.getFocalMax(), "'to' emptied for UNIFOCAL (V0018)");
        assertEquals("Nikon", m.getProducer().getCompany().getName());

        CameraLens telephoto = lens("lens:af-i-nikkor-500mm-f4d-ed-if-1994/v1@nikon-f#af-d");
        assertEquals(CameraLensKind.TELE, telephoto.getVersion().getModel().getKind());
        assertEquals(List.of(10, 7), ownCounts(telephoto.getVersion().getModel()));

        // one model, ten mounts (nine until B3)
        assertEquals(10, count("select count(l) from CameraLens l where l.version.model.sourceKey = 'lens:samyang-135mm-f2-ed-umc-2015'"));
    }

    @Test
    void aLensWithoutMountIsOnTheUnknownMount() {
        CameraLens metrogon = lens("lens:bl-metrogon-6in-f6.3-1940/v1@unknown#unknown");
        assertEquals("Unknown mount", metrogon.getMount().getName(), "moved from 'no mount' (V0024)");
        assertEquals(Certainty.UNKNOWN, metrogon.getMountCertainty(), "empty after V0024, UNKNOWN since V0026");
        assertEquals(ApplicationArea.CAMERA, metrogon.getApplicationArea());
        assertTrue(metrogon.getVersion().getModel().getMilestone());
        assertEquals(Certainty.PROBABLE, metrogon.getVersion().getModel().getDatingCertainty(), "doubtful with a year until V0029 (A2d)");
        assertEquals("Bausch & Lomb", metrogon.getVersion().getModel().getProducer().getCompany().getName());
    }

    @Test
    void fujiModelsSinceB1AndFujiMountsSinceB2() {
        // B1 (V0042): 178 of the 210 new models are Fujifilm's, with the company's new lens-producer role;
        // their lenses come in B3; the five Fuji mounts came in B2 (V0045, XM, L5.6)
        assertEquals(178, count("select count(m) from CameraLensModel m where m.producer.company.sourceKey = 'maker:fujifilm'"));
        assertEquals(5, count("select count(m) from CameraLensMount m where m.sourceKey in "
                + "('mount:fujica-x', 'mount:fujifilm-x', 'mount:fujifilm-gfx', 'mount:fuji-gx680', 'mount:fujica-g690')"));
        assertEquals(1, count("select count(c) from PhotoEquipmentCompany c where c.sourceKey = 'maker:fujifilm'"),
                "the company exists for the camera producer Fuji");
        assertEquals(1, count("select count(p) from CameraLensProducer p where p.company.sourceKey = 'maker:fujifilm'"));
    }

    @Test
    void theCameraProducersHaveTheirCompanies() {
        CameraProducer leica = em.createQuery("select p from CameraProducer p where p.company.name = 'Leitz'", CameraProducer.class)
                .getSingleResult();
        assertEquals("Leitz", leica.getCompany().getName());
        assertEquals(1886, leica.getFromYear());
        assertNull(leica.getToYear(), "ongoing");
        assertEquals("Chinon (Sanshin Seisakusho)", em.createQuery(
                "select p.company.fullName from CameraProducer p where p.company.name = 'Chinon'", String.class).getSingleResult());
        assertNull(em.createQuery("select p.company.sourceKey from CameraProducer p where p.company.name = 'testCP001'", String.class)
                .getSingleResult());
    }

    // ── V0024 (lens model update A1a; lenses.md L18.19) ─────────────

    private CameraLensMount mount(String sourceKey) {
        return em.createQuery("select m from CameraLensMount m where m.sourceKey = :k", CameraLensMount.class)
                .setParameter("k", sourceKey).getSingleResult();
    }

    @Test
    void everyLensHasAnApplicationArea() {
        assertEquals(0, count("select count(l) from CameraLens l where l.applicationArea is null"));
        assertEquals(0L, ((Number) em.createNativeQuery(
                "select count(*) from camera_lens where application_area is null").getSingleResult()).longValue());
    }

    @Test
    void theApplicationAreasMatchTheSpec() {
        String jpql = "select count(l) from CameraLens l where l.applicationArea = :a";
        String onUnknown = jpql + " and l.mount.sourceKey = 'mount:unknown'";
        long[][] expected = {{13788, 621}, {184, 104}, {72, 72}, {5, 4}}; // since B3 (V0051)
        ApplicationArea[] areas = {ApplicationArea.CAMERA, ApplicationArea.ENLARGER, ApplicationArea.CINE, ApplicationArea.PROJECTION};
        for (int i = 0; i < areas.length; i++) {
            assertEquals(expected[i][0], em.createQuery(jpql, Long.class).setParameter("a", areas[i]).getSingleResult(), areas[i] + "");
            assertEquals(expected[i][1], em.createQuery(onUnknown, Long.class).setParameter("a", areas[i]).getSingleResult(),
                    areas[i] + " on the Unknown mount");
        }
        // EA: an enlarger lens on a camera mount (Leica screw mount)
        assertEquals(35, count("select count(l) from CameraLens l where l.mount.sourceKey = 'mount:leica-ltm' "
                + "and l.applicationArea = photracs.model.ApplicationArea.ENLARGER"));
    }

    @Test
    void theRolleiDuplicatesOnFixedAreGone() {
        List<Long> deleted = List.of(3111L, 3116L, 3121L, 3127L, 3134L, 3814L, 5678L, 6981L, 6994L, 7880L,
                8664L, 8680L, 9741L, 9753L, 9759L);
        assertEquals(0, em.createQuery("select count(l) from CameraLens l where l.id in :ids", Long.class)
                .setParameter("ids", deleted).getSingleResult());
        assertEquals(14049, count("select count(l) from CameraLens l"), "since B3 (V0051)");
        assertEquals(313, count("select count(l) from CameraLens l where l.mount.sourceKey = 'mount:fixed'"));
        assertEquals(0, count("select count(l) from CameraLens l where l.mount.sourceKey = 'mount:fixed' and exists "
                + "(select o from CameraLens o where o.version.model = l.version.model and o.mount.sourceKey = 'mount:rollei-slx')"));
    }

    @Test
    void theUnknownMountHoldsTheLensesWithoutAKnownMount() {
        CameraLensMount unknown = mount("mount:unknown");
        assertEquals(53L, unknown.getId());
        assertEquals("Unknown mount", unknown.getName());
        assertEquals(CameraLensMountKind.UNKNOWN, unknown.getKind());
        assertEquals(801, count("select count(l) from CameraLens l where l.mount.id = 53"), "666 + 135 of B3 (V0051)");
        assertEquals(801, count("select count(l) from CameraLens l where l.mount.id = 53 "
                + "and l.mountCertainty = photracs.model.Certainty.UNKNOWN"), "empty after V0024, UNKNOWN since V0026");
        assertEquals(0, count("select count(m) from CameraLensMount m where m.name = 'X-Mount' or m.sourceKey in "
                + "('mount:cine', 'mount:enlarger', 'mount:projection', 'mount:interchangeable')"));
        assertEquals(7, count("select count(x) from CameraLensMount2CameraProducer x"));
    }

    @Test
    void theMountKinds() {
        for (String key : List.of("mount:attachment", "mount:canon-ex", "mount:contaflex-front", "mount:retina-front")) {
            assertEquals(CameraLensMountKind.ATTACHMENT, mount(key).getKind(), key);
        }
        assertEquals(CameraLensMountKind.THREAD, mount("mount:m39-enlarger").getKind());
        assertEquals(CameraLensMountKind.BARREL, mount("mount:barrel").getKind());
        assertEquals(CameraLensMountKind.SHUTTER, mount("mount:shutter").getKind());
        assertEquals(CameraLensMountKind.FIXED, mount("mount:fixed").getKind());
        assertEquals(CameraLensMountKind.BAYONET, mount("mount:nikon-f").getKind());
        assertEquals(CameraLensMountKind.ADAPTER_SYSTEM, mount("mount:t2").getKind());
        // the small mounts got their kind from the export's mounts file (SM, IK, MCK; B2, V0045);
        // the kind is NOT NULL since then (MKN)
        assertEquals(CameraLensMountKind.BAYONET, mount("mount:mamiya-c").getKind());
        assertEquals(CameraLensMountKind.FIXED, mount("mount:ricoh-gxr").getKind());
        assertEquals(CameraLensMountKind.ADAPTER_SYSTEM, mount("mount:visoflex").getKind());
        assertEquals(0, count("select count(m) from CameraLensMount m where m.kind is null"));
    }
}
