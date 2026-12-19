package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Versions and generations, phase A3a-1 of the lens model update (migration
 * V0030; lenses.md L18.5, L18.6, L18.18, L18.19; decisions VK, VA, KN, VN,
 * VNO, VY, LV): one version per model, one generation "unknown" per mount,
 * and every lens points to the version of its own model and the generation
 * of its own mount. Since B3 (V0051) the export's versions: 910 models have
 * more than one, every model keeps its version /v1.
 */
@SpringBootTest
class LensVersionsAndGenerationsTest {

    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private long count(String sql) {
        return tx.execute(s -> ((Number) em.createNativeQuery(sql).getSingleResult()).longValue());
    }

    @Test
    void everyModelHasItsVersionV1AndTheExportsFurtherVersions() {
        assertEquals(9252, count("select count(*) from camera_lens_version"), "7,999 /v1 + 1,253 further versions of B3");
        assertEquals(0, count("select count(*) from camera_lens_model m where not exists (select 1"
                + " from camera_lens_version v where v.model_id = m.id and v.source_key = m.source_key || '/v1')"),
                "version key <model key>/v1 (L18.18)");
        assertEquals(910, count("select count(*) from camera_lens_model m"
                + " where (select count(*) from camera_lens_version v where v.model_id = m.id) > 1"));
        assertEquals(0, count("select count(*) from camera_lens_version v join camera_lens_model m on m.id = v.model_id"
                + " where v.source_key not like m.source_key || '/v%'"), "version key <model key>/v<n> (L18.18)");
    }

    @Test
    void versionNamesAndNotesCameWithB3() {
        // VN: the export fills the name (empty until B3, V0051)
        assertEquals(1746, count("select count(*) from camera_lens_version where name is not null"));
        assertEquals(5565, count("select count(*) from camera_lens_version where note is not null"));
    }

    @Test
    void everyMountHasOneUnknownGeneration() {
        // one per mount, plus the real lists of Leica R (5) and Nikon F (6) since B2 (V0045)
        assertEquals(count("select count(*) from camera_lens_mount") + 11, count("select count(*) from camera_lens_mount_generation"));
        assertEquals(11, count("select count(*) from camera_lens_mount_generation where name <> 'unknown'"));
        assertEquals(0, count("select count(*) from camera_lens_mount t"
                + " where (select count(*) from camera_lens_mount_generation g where g.mount_id = t.id"
                + " and g.name = 'unknown' and 'mount:' || g.source_key = t.source_key || '#unknown') <> 1"),
                "KN: one generation \"unknown\", key <mount id>#unknown");
        String unknown = tx.execute(s -> (String) em.createNativeQuery(
                "select g.source_key from camera_lens_mount_generation g join camera_lens_mount t on t.id = g.mount_id"
                        + " where t.source_key = 'mount:unknown'").getSingleResult());
        assertEquals("unknown#unknown", unknown);
    }

    @Test
    void everyLensHasAVersionOfItsModelAndAGenerationOfItsMount() {
        assertEquals(0, count("select count(*) from camera_lens where version_id is null or generation_id is null"));
        assertEquals(0, count("select count(*) from camera_lens l left join camera_lens_version v on v.id = l.version_id"
                + " where v.id is null")); // the model only through the version since A3c-2 (V0035)
        // every version has a lens; the 210 new models of B1 (V0042) got theirs in B3 (V0051)
        assertEquals(0, count("select count(*) from camera_lens_version v where not exists (select 1 from camera_lens l"
                + " where l.version_id = v.id)"));
        assertEquals(0, count("select count(*) from camera_lens l left join camera_lens_mount_generation g"
                + " on g.id = l.generation_id where g.mount_id is not l.mount_id"));
        assertEquals(0, count("select count(*) from camera_lens where name_addition is not null"));
    }

    @Test
    void theElmaritR35LensReadsThroughItsVersion() {
        tx.executeWithoutResult(s -> {
            CameraLens lens = em.createQuery("select l from CameraLens l where l.version.model.id = 2361 order by l.id",
                    CameraLens.class).getResultList().get(0);
            assertEquals("Elmarit-R 35 mm f/2,8", lens.getVersion().getModel().getName(), "LV: the model only through the version since A3c-2");
            assertEquals("lens:elmarit-r-35mm-f2-8-1964/v1", lens.getVersion().getSourceKey());
            // since B3 (V0051): version I (1964-1974), the lens on Leica R generation 1-cam, two more versions
            assertEquals("I", lens.getVersion().getName());
            assertEquals(Certainty.PROBABLE, lens.getVersion().getDatingCertainty());
            assertEquals(1964, lens.getVersion().getFromEarliest());
            assertEquals("lens:elmarit-r-35mm-f2-8-1964/v1@leica-r#1-cam", lens.getSourceKey());
            assertEquals(6, count("select count(*) from camera_lens l join camera_lens_version v on v.id = l.version_id"
                    + " where v.model_id = 2361"));
            assertEquals("1-cam", lens.getGeneration().getName());
            assertEquals(lens.getMount().getId(), lens.getGeneration().getMount().getId());
            assertEquals(lens.getMount().getSourceKey().substring("mount:".length()) + "#1-cam",
                    lens.getGeneration().getSourceKey());
        });
    }

    @Test
    void aNewVersionHasTheDefaults() {
        CameraLensVersion fresh = new CameraLensVersion();
        assertEquals(Certainty.UNKNOWN, fresh.getDatingCertainty());
        assertFalse(fresh.getFromCirca());
        assertFalse(fresh.getToOngoing());
    }
}
