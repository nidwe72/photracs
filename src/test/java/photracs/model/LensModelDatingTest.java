package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;

import java.util.List;
import java.util.Map;
import java.util.TreeMap;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Model dating, phase A2b of the lens model update (migration V0027;
 * lenses.md L18.12, L18.18, L18.19; decisions DC, DF, YI, UM2, MDT, IB; R1
 * answer Q1): the eight dating fields on the model, filled from the old
 * year / year_to / doubtful (dropped in A2d, V0029) and the source's year
 * ranges; since B1 (V0042) the export's dating (lens_model_dating.yaml) with
 * circa, ongoing, reason and certainty, and the 210 new models.
 */
@SpringBootTest
class LensModelDatingTest {

    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private long count(String where) {
        return tx.execute(s -> ((Number) em.createNativeQuery(
                "select count(*) from camera_lens_model where " + where).getSingleResult()).longValue());
    }

    @Test
    void theCountsPerCertaintyMatchTheSpec() {
        Map<String, Long> got = new TreeMap<>();
        tx.executeWithoutResult(s -> {
            for (Object o : em.createNativeQuery(
                    "select dating_certainty, count(*) from camera_lens_model group by 1").getResultList()) {
                Object[] r = (Object[]) o;
                got.put((String) r[0], ((Number) r[1]).longValue());
            }
        });
        // A2b (V0027) gave SURE 2,661, PROBABLE 3,401, GUESSED 1,691, UNKNOWN 36; B1 (V0042) replaced them by the
        // export's dating (IA), including the 210 new models
        assertEquals(Map.of("SURE", 2585L, "PROBABLE", 3311L, "GUESSED", 2067L, "UNKNOWN", 36L), got,
                "lens_model_dating.yaml of the full export (B1)");
        assertEquals(0, count("dating_certainty is null"), "every model has a dating certainty");
    }

    @Test
    void theExportDatingOfB1() {
        // B1 (V0042): the export's from / to in its three forms (G9): exact year, range, ongoing
        assertEquals(7999, count("1 = 1"));
        assertEquals(6281, count("from_earliest = from_latest"), "exact from years");
        assertEquals(1682, count("from_earliest < from_latest"), "from ranges");
        assertEquals(0, count("(from_earliest is null) <> (from_latest is null)"));
        assertEquals(1665, count("to_earliest is not null and to_earliest = to_latest"), "exact to years");
        assertEquals(0, count("(to_earliest is null) <> (to_latest is null)"));
        assertEquals(36, count("from_earliest is null and to_latest is null"), "the UNKNOWN models");
        assertEquals(320, count("from_circa <> 0"));
        assertEquals(636, count("to_ongoing <> 0"));
        assertEquals(7999, count("dating_reason is not null"), "every model has a reason (LN)");
    }

    @Test
    void theSaveRulesOfMdtHoldOnEveryModel() {
        assertEquals(0, count("from_earliest > from_latest"), "fromEarliest <= fromLatest");
        assertEquals(0, count("to_earliest > to_latest"), "toEarliest <= toLatest");
        assertEquals(0, count("from_earliest > to_latest"), "fromEarliest <= toLatest");
        assertEquals(0, count("to_ongoing <> 0 and (to_earliest is not null or to_latest is not null)"),
                "ongoing only with empty to years");
    }

    @Test
    void aSourcedEndYearCapsTheLatestFromYear() {
        // R1 Q1: from latest = min(year_max, to); the Rikenon-P zooms (year_max 1999 is only the line's end)
        for (String key : List.of("lens:rikenon-p-35-200mm-f4-5.6-1984u", "lens:rikenon-p-75-300mm-f4.5-5.8-1984u")) {
            CameraLensModel m = model(key);
            assertEquals(1984, m.getFromEarliest(), key);
            assertEquals(1987, m.getFromLatest(), key);
            assertEquals(1987, m.getToLatest(), key);
            assertEquals(Certainty.GUESSED, m.getDatingCertainty(), key);
        }
    }

    @Test
    void theSpecExampleElmaritR35() {
        CameraLensModel m = tx.execute(s -> em.find(CameraLensModel.class, 2361L));
        assertEquals("Elmarit-R 35 mm f/2,8", m.getName());
        assertEquals(1964, m.getFromEarliest());
        assertEquals(1964, m.getFromLatest());
        assertFalse(m.getFromCirca());
        assertEquals(1996, m.getToEarliest());
        assertEquals(1996, m.getToLatest());
        assertFalse(m.getToOngoing());
        assertEquals(Certainty.SURE, m.getDatingCertainty());
        assertEquals("Introduction and end years after Wikipedia's Leica R lens table.", m.getDatingReason(), "B1 (V0042)");
    }

    @Test
    void theRequiredColumnsHaveTheirDefaults() {
        Map<String, Object[]> cols = new TreeMap<>();
        tx.executeWithoutResult(s -> {
            for (Object o : em.createNativeQuery("select name, \"notnull\", dflt_value from pragma_table_info('camera_lens_model')"
                    + " where name in ('from_circa', 'to_ongoing', 'dating_certainty')").getResultList()) {
                Object[] r = (Object[]) o;
                cols.put((String) r[0], new Object[]{((Number) r[1]).intValue(), r[2]});
            }
        });
        assertArrayEquals(new Object[]{1, "0"}, cols.get("from_circa"));
        assertArrayEquals(new Object[]{1, "0"}, cols.get("to_ongoing"));
        assertArrayEquals(new Object[]{1, "'UNKNOWN'"}, cols.get("dating_certainty"));
        CameraLensModel fresh = new CameraLensModel();
        assertEquals(Certainty.UNKNOWN, fresh.getDatingCertainty());
        assertFalse(fresh.getFromCirca());
        assertFalse(fresh.getToOngoing());
    }

    @Test
    void theOldYearYearToAndDoubtfulColumnsAreGone() {
        // A2d (V0029, decision IB): dropped; Hibernate must not re-add them either
        long left = tx.execute(s -> ((Number) em.createNativeQuery(
                "select count(*) from pragma_table_info('camera_lens_model') where name in ('year', 'year_to', 'doubtful')")
                .getSingleResult()).longValue());
        assertEquals(0, left);
    }

    private CameraLensModel model(String key) {
        return tx.execute(s -> em.createQuery("select m from CameraLensModel m where m.sourceKey = :k", CameraLensModel.class)
                .setParameter("k", key).getSingleResult());
    }
}
