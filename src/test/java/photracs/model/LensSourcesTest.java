package photracs.model;

import jakarta.persistence.EntityManager;
import jakarta.persistence.PersistenceException;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Sources and the source key history, phase B0 of the lens model update
 * (migration V0039; lenses.md L18.13, L18.32; decisions ND, SK, RP): both
 * tables exist and the history is empty until the export import fills it; the
 * kind list and the required history columns are enforced by the database.
 * Since B5 (V0040) the sources hold the thelensdb pages of the market prices,
 * since B3 (V0051) the history the old keys of the lenses updated in place.
 */
@SpringBootTest
@Transactional
class LensSourcesTest {

    @Autowired EntityManager em;

    private long count(String jpql) {
        return em.createQuery(jpql, Long.class).getSingleResult();
    }

    @Test
    void theSourcesAreTheThelensdbPagesOfTheMarketPricesAndTheHistoryHoldsTheLensKeysOfB3() {
        // B5 (V0040, V0044): one source per thelensdb page of a stored market price
        assertEquals(3874, count("select count(s) from Source s"));
        assertEquals(3874, count("select count(s) from Source s where s.kind = photracs.model.SourceKind.DATABASE"
                + " and s.sourceKey like 'url:https://thelensdb.com/%'"));
        // B3 (V0051, RP): one row per lens whose key changed in place
        assertEquals(11281, count("select count(h) from SourceKeyHistory h"));
        assertEquals(11281, count("select count(h) from SourceKeyHistory h where h.phase = 'B3'"
                + " and h.recordType = photracs.model.SourceKeyRecordType.LENS"));
    }

    @Test
    void aSourceAndAKeyHistoryRowRoundTrip() {
        Source s = new Source();
        s.setTitle("Leica R bayonet");
        s.setLink("https://en.wikipedia.org/wiki/Leica_R_bayonet");
        s.setKind(SourceKind.WEBSITE);
        s.setSourceKey("url:https://en.wikipedia.org/wiki/Leica_R_bayonet");
        em.persist(s);
        SourceKeyHistory h = new SourceKeyHistory();
        h.setRecordType(SourceKeyRecordType.LENS);
        h.setRecordId(193L);
        h.setOldKey("lens:probe-35mm@leica-r");
        h.setNewKey("lens:elmarit-r-35mm-f2-8-1964/v1@leica-r#1-cam");
        h.setPhase("B3");
        em.persist(h);
        em.flush();
        em.clear();
        Source back = em.find(Source.class, s.getId());
        assertEquals(SourceKind.WEBSITE, back.getKind());
        assertEquals("url:https://en.wikipedia.org/wiki/Leica_R_bayonet", back.getSourceKey());
        assertNull(back.getAuthor());
        SourceKeyHistory hb = em.createQuery(
                "select h from SourceKeyHistory h where h.oldKey = :k", SourceKeyHistory.class)
                .setParameter("k", "lens:probe-35mm@leica-r").getSingleResult();
        assertEquals(SourceKeyRecordType.LENS, hb.getRecordType());
        assertEquals(193L, hb.getRecordId());
        assertEquals("B3", hb.getPhase());
    }

    @Test
    void theDatabaseRefusesAnUnknownKindAndAHistoryRowWithoutOldKey() {
        assertThrows(PersistenceException.class, () -> em.createNativeQuery(
                "insert into source (kind, source_key) values ('PATENT', 'url:probe')").executeUpdate());
        assertThrows(PersistenceException.class, () -> em.createNativeQuery(
                "insert into source_key_history (record_type, record_id, phase) values ('LENS', 1, 'B3')")
                .executeUpdate());
        assertThrows(PersistenceException.class, () -> em.createNativeQuery(
                "insert into source_key_history (record_type, record_id, old_key, phase) values ('MOUNT', 1, 'a', 'B3')")
                .executeUpdate());
    }
}
