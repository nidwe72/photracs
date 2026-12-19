package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.DataFormData;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.appconfig.DataFormElementType;
import sciens.cyrodracs.appconfig.ValidityResult;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The lens dating fields, phase B1 of the lens model update (migrations
 * V0042 / V0043; lenses.md L18.12, L18.19 B1; decisions MDT, IB, UL; review
 * 9 F8): the eight MDT fields on the lens instead of the empty from_year /
 * to_year, empty on every stored lens until B3; the dating block on the lens
 * form with the MDT save rules; the new models of B1 with their version /v1.
 * Saved records are put back.
 */
@SpringBootTest
class LensDatingTest {

    private static final long LENS = 1L;

    @Autowired AppConfigStore store;
    @Autowired DataFormPersistenceService persistence;
    @Autowired DataFormSaveService saveService;
    @Autowired CameraLensRepository lenses;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private long count(String sql) {
        return tx.execute(s -> ((Number) em.createNativeQuery(sql).getSingleResult()).longValue());
    }

    private Map<String, String> check(long id, Object... kv) {
        Map<String, Object> values = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) values.put((String) kv[i], kv[i + 1]);
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        d.setEntityId(id);
        d.setValues(values);
        Map<String, String> out = new LinkedHashMap<>();
        for (ValidityResult r : persistence.check(d)) out.put(r.getElement(), r.getMessage());
        return out;
    }

    @Test
    void theLensHasTheEightDatingColumnsAndNoOldYears() {
        Map<String, Object[]> cols = new TreeMap<>();
        tx.executeWithoutResult(s -> {
            for (Object o : em.createNativeQuery("select name, \"notnull\", 'd:' || coalesce(dflt_value, '-')"
                    + " from pragma_table_info('camera_lens')").getResultList()) {
                Object[] r = (Object[]) o;
                cols.put((String) r[0], new Object[]{((Number) r[1]).intValue(), r[2]});
            }
        });
        assertFalse(cols.containsKey("from_year"));
        assertFalse(cols.containsKey("to_year"));
        for (String c : List.of("from_earliest", "from_latest", "to_earliest", "to_latest", "dating_reason")) {
            assertArrayEquals(new Object[]{0, "d:-"}, cols.get(c), c);
        }
        assertArrayEquals(new Object[]{1, "d:0"}, cols.get("from_circa"));
        assertArrayEquals(new Object[]{1, "d:0"}, cols.get("to_ongoing"));
        assertArrayEquals(new Object[]{1, "d:'UNKNOWN'"}, cols.get("dating_certainty"));
        assertEquals(0, count("select count(*) from camera_lens where from_earliest is not null or from_latest is not null"
                + " or to_earliest is not null or to_latest is not null or from_circa <> 0 or to_ongoing <> 0"
                + " or dating_certainty <> 'UNKNOWN' or dating_reason is not null"), "empty until B3 (UL)");
        CameraLens fresh = new CameraLens();
        assertEquals(Boolean.FALSE, fresh.getFromCirca());
        assertEquals(Boolean.FALSE, fresh.getToOngoing());
        assertEquals(Certainty.UNKNOWN, fresh.getDatingCertainty());
    }

    @Test
    void theLensFormHasTheDatingBlockAfterTheApplicationArea() {
        Map<String, DataFormElement> e = store.getAppConfig().getDataForms().get("lensForm").getElements();
        List<String> codes = List.copyOf(e.keySet());
        int area = codes.indexOf("applicationArea");
        assertEquals(List.of("fromEarliest", "fromLatest", "fromCirca", "toEarliest", "toLatest", "toOngoing",
                "datingCertainty", "datingReason", "mountCertainty", "apertureMechanism", "focusDrive", "stabilised",
                "oftenSoldAsKit", "shutterOptions", "notes"), codes.subList(area + 1, codes.size()));
        Map<String, DataFormElementType> types = Map.of(
                "fromEarliest", DataFormElementType.YEAR_PICKER, "fromLatest", DataFormElementType.YEAR_PICKER,
                "fromCirca", DataFormElementType.CHECKBOX, "toEarliest", DataFormElementType.YEAR_PICKER,
                "toLatest", DataFormElementType.YEAR_PICKER, "toOngoing", DataFormElementType.CHECKBOX,
                "datingCertainty", DataFormElementType.SELECT, "datingReason", DataFormElementType.INPUT_STRING);
        types.forEach((code, type) -> {
            assertEquals(type, e.get(code).getType(), code);
            assertEquals(code, e.get(code).bindingPath(), code);
            assertNull(e.get(code).getBindingProblem(), code);
            assertEquals(code.equals("datingCertainty"), e.get(code).isMandatory(), code);
        });
        assertEquals(List.of("SURE", "PROBABLE", "GUESSED", "UNKNOWN"), e.get("datingCertainty").getOptions());
        assertEquals("lensToOngoingValid", e.get("toOngoing").getValidityRule().getExpressionRef());
        assertTrue(store.getIssues().stream().noneMatch(i -> i.toString().contains("lensForm")),
                store.getIssues().toString());
    }

    @Test
    void theSaveRulesOfMdtHoldOnTheLens() {
        assertEquals(Map.of(), check(LENS));
        assertEquals(Map.of("toLatest", "Must not be before toEarliest."),
                check(LENS, "toEarliest", 1990, "toLatest", 1980));
        assertEquals(Map.of("toOngoing", "Only with empty toEarliest and toLatest."),
                check(LENS, "toOngoing", true, "toLatest", 1990));
        assertEquals(Map.of(), check(LENS, "toOngoing", true));
    }

    @Test
    void theDatingFieldsOfALensAreSaved() {
        CameraLens before = lenses.findById(LENS).orElseThrow();
        undo.add(() -> tx.executeWithoutResult(s -> {
            CameraLens l = lenses.findById(LENS).orElseThrow();
            l.setFromEarliest(before.getFromEarliest());
            l.setFromLatest(before.getFromLatest());
            l.setFromCirca(before.getFromCirca());
            l.setToOngoing(before.getToOngoing());
            l.setDatingCertainty(before.getDatingCertainty());
            l.setDatingReason(before.getDatingReason());
            lenses.save(l);
        }));
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        d.setEntityId(LENS);
        d.setValues(new LinkedHashMap<>(Map.of("fromEarliest", 1970, "fromLatest", 1972, "fromCirca", true,
                "toOngoing", true, "datingCertainty", "PROBABLE", "datingReason", "dealer catalogue")));
        saveService.save(d);
        CameraLens l = lenses.findById(LENS).orElseThrow();
        assertEquals(1970, l.getFromEarliest());
        assertEquals(1972, l.getFromLatest());
        assertEquals(Boolean.TRUE, l.getFromCirca());
        assertEquals(Boolean.TRUE, l.getToOngoing());
        assertEquals(Certainty.PROBABLE, l.getDatingCertainty());
        assertEquals("dealer catalogue", l.getDatingReason());
    }

    @Test
    void theNewModelsOfB1HaveTheirVersionAndTheirLensesSinceB3() {
        assertEquals(210, count("select count(*) from camera_lens_model where id > 7789"));
        assertEquals(210, count("select count(*) from camera_lens_model m join camera_lens_version v on v.model_id = m.id"
                + " and v.source_key = m.source_key || '/v1' where m.id > 7789 and m.name is not null"
                + " and m.kind is not null and m.producer_id is not null and m.dating_reason is not null"));
        assertEquals(271, count("select count(*) from camera_lens l join camera_lens_version v on v.id = l.version_id"
                + " where v.model_id > 7789"), "their lenses came in B3 (V0051)");
        CameraLensModel zonlai = tx.execute(s -> em.createQuery(
                        "select m from CameraLensModel m where m.sourceKey = :k", CameraLensModel.class)
                .setParameter("k", "lens:7artisans-zonlai-discover-35mm-f1.8-2015").getSingleResult());
        assertEquals("Zonlai Discover 35 mm f/1,8", zonlai.getName());
        assertEquals(2015, zonlai.getFromEarliest());
        assertEquals(Certainty.PROBABLE, zonlai.getDatingCertainty());
    }
}
