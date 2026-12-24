package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.DataForm;
import sciens.cyrodracs.appconfig.DataFormData;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.appconfig.DataFormElementType;
import sciens.cyrodracs.appconfig.ParentLink;
import sciens.cyrodracs.appconfig.TableColumn;
import sciens.cyrodracs.appconfig.service.DataFormEvaluationService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.GridDataService;
import sciens.cyrodracs.appconfig.service.ViewDataService;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Versions, lenses and lens facts (lens model update, phase B3; lenses.md
 * L18.5, L18.14, L18.16, L18.19 B3, L18.25, L18.33; decisions VK, VF, LF,
 * VT, AN, RL, SO, UN). V0051 imported the versions and lenses of
 * {@code lens.yaml} of the full export with their facts; V0052 shows them on
 * the version, lens and model forms and adds the group "Master data".
 */
@SpringBootTest
class LensVersionsAndFactsTest {

    static final String ELMARIT = "lens:elmarit-r-35mm-f2-8-1964";
    static final String NOCTILUX_V1 = "lens:noctilux-m-asph-35mm-f1.2-2026/v1";
    static final String NIKKOR_AI_P = "lens:nikkor-ai-p-45mm-f2.8-2001/v1@nikon-f#ai-s";

    @Autowired AppConfigStore store;
    @Autowired DataFormSaveService saveService;
    @Autowired DataFormEvaluationService evaluation;
    @Autowired GridDataService grids;
    @Autowired ViewDataService viewData;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private long count(String jpql) {
        return tx.execute(s -> em.createQuery(jpql, Long.class).getSingleResult());
    }

    private long id(String entity, String key) {
        return tx.execute(s -> em.createQuery("select x.id from " + entity + " x where x.sourceKey = :k", Long.class)
                .setParameter("k", key).getSingleResult());
    }

    private DataForm form(String code) {
        return store.getAppConfig().getDataForms().get(code);
    }

    private static List<String> headers(DataFormElement grid) {
        return grid.getTableColumns().stream().map(TableColumn::getHeader).toList();
    }

    // ── the data of V0051 ─────────────────────────────────────────

    @Test
    void theVersionsLensesAndFactsArrived() {
        assertEquals(9252, count("select count(v) from CameraLensVersion v"));
        assertEquals(14049, count("select count(l) from CameraLens l"));
        assertEquals(81, count("select count(f) from FilterSystem f"));
        assertEquals(1125, count("select count(h) from LensHood h"));
        assertEquals(8, count("select count(d) from FocusDrive d"));
        assertEquals(1214, count("select count(n) from CameraLensNote n"));
        assertEquals(62, count("select count(p) from CameraLensPrice p"));
        assertEquals(42, count("select count(m) from CameraLensModel m where m.converterFactor is not null"));
        assertEquals(0, count("select count(m) from CameraLensModel m where m.converterFactor is not null"
                + " and m.kind <> photracs.model.CameraLensKind.CONVERTER"), "only converters (LF)");
        assertEquals(0, count("select count(m) from CameraLensModel m where m.converterFactor > 10"),
                "values above 10 are focal lengths, not stored (L18.33)");
        tx.executeWithoutResult(s -> {
            List<CameraLensVersion> versions = em.createQuery("select v from CameraLensVersion v where v.model.sourceKey = :k"
                    + " order by v.sourceKey", CameraLensVersion.class).setParameter("k", ELMARIT).getResultList();
            assertEquals(List.of("I", "II", "III"), versions.stream().map(CameraLensVersion::getName).toList());
            CameraLensVersion one = versions.get(0);
            assertEquals(310.0, one.getWeightG());
            assertEquals(0.3, one.getMinFocusM());
            assertEquals(6, one.getApertureBlades());
            assertEquals("12564", one.getHood().getCode());
            assertEquals(0.17, versions.get(2).getMaxMagnification());
            assertEquals(List.of("Series 6"), em.createQuery("select j.filterSystem.name from CameraLensVersionFilterSystem j"
                    + " where j.version = :v", String.class).setParameter("v", one).getResultList());
            FilterSystem series = em.createQuery("select f from FilterSystem f where f.name = 'Series 6'", FilterSystem.class)
                    .getSingleResult();
            assertEquals(FilterSystemKind.SERIES, series.getKind());
            assertEquals(6.0, series.getSize());

            CameraLensPrice price = em.createQuery("select p from CameraLensPrice p where p.version.sourceKey = :k",
                    CameraLensPrice.class).setParameter("k", NOCTILUX_V1).getSingleResult();
            assertEquals(8950.0, price.getAmount());
            assertEquals("EUR", price.getCurrency());
            assertEquals(2026, price.getYear());

            CameraLens nikkor = em.createQuery("select l from CameraLens l where l.sourceKey = :k", CameraLens.class)
                    .setParameter("k", NIKKOR_AI_P).getSingleResult();
            assertEquals(ApertureMechanism.AUTOMATIC, nikkor.getApertureMechanism());
            assertEquals("Manual helicoid", nikkor.getFocusDrive().getName());
            assertEquals(2L, em.createQuery("select count(n) from CameraLensNote n where n.lens = :l", Long.class)
                    .setParameter("l", nikkor).getSingleResult());
        });
        // order codes: names of kind CODE on a version of the name's model (VT)
        assertEquals(568, count("select count(n) from CameraLensModelName n where n.version is not null"));
        assertEquals(0, count("select count(n) from CameraLensModelName n where n.version is not null"
                + " and (n.model <> n.version.model or n.kind <> photracs.model.CameraLensModelNameKind.CODE)"));
    }

    @Test
    void aNewLensStartsWithUnknownMechanismAndNotAKit() {
        CameraLens fresh = new CameraLens();
        assertEquals(ApertureMechanism.UNKNOWN, fresh.getApertureMechanism());
        assertFalse(fresh.getOftenSoldAsKit());
        assertNull(fresh.getStabilised(), "empty = not known");
        assertNull(new CameraLensVersion().getApertureScale(), "optional (AN)");
    }

    // ── the screens of V0052 ──────────────────────────────────────

    @Test
    void theVersionFormShowsTheFactsFiltersOrderCodesAndPrices() {
        Map<String, DataFormElement> e = form("lensVersionForm").getElements();
        assertEquals(DataFormElementType.INPUT_NUMBER, e.get("weightG").getType());
        assertEquals(DataFormElementType.CHECKBOX, e.get("roundedBlades").getType());
        assertEquals(DataFormElementType.SELECT, e.get("apertureScale").getType());
        assertFalse(e.get("apertureScale").isMandatory());
        assertEquals(List.of("F_NUMBER", "RELATIVE_EXPOSURE"), e.get("apertureScale").getOptions());
        assertEquals(DataFormElementType.ENTITY_SELECT, e.get("hood").getType());
        assertFalse(e.get("hood").isMandatory());
        assertEquals("version", e.get("filters").getParentReference());
        assertEquals("lensVersionFilterForm", e.get("filters").getDataFormRef());
        assertEquals(List.of("Filter system"), headers(e.get("filters")));
        assertEquals("lensVersionOrderCodeForm", e.get("orderCodes").getDataFormRef());
        assertEquals(List.of("Code", "Note"), headers(e.get("orderCodes")));
        assertEquals("lensPriceForm", e.get("pricesNew").getDataFormRef());
        assertEquals(List.of("Amount", "Currency", "Year", "Market", "Note"), headers(e.get("pricesNew")));
        assertEquals(List.of("version", "amount", "currency", "year", "market", "note", "source"),
                List.copyOf(form("lensPriceForm").getElements().keySet()));
        long noctilux = id("CameraLensVersion", NOCTILUX_V1);
        assertEquals(1, grids.getGridData("lensVersionForm", "filters", noctilux, Map.of(), 0, 50).totalCount());
        assertEquals(1, grids.getGridData("lensVersionForm", "orderCodes", noctilux, Map.of(), 0, 50).totalCount());
        assertEquals(1, grids.getGridData("lensVersionForm", "pricesNew", noctilux, Map.of(), 0, 50).totalCount());
    }

    @Test
    void theLensFormShowsMechanismFocusDriveAndNotes() {
        Map<String, DataFormElement> e = form("lensForm").getElements();
        assertEquals(DataFormElementType.SELECT, e.get("apertureMechanism").getType());
        assertTrue(e.get("apertureMechanism").isMandatory());
        assertEquals(List.of("MANUAL", "CAMERA_CONTROLLED", "PRESET", "AUTOMATIC", "ROTATING_DISC", "ELECTROMAGNETIC",
                "WATERHOUSE", "IN_SHUTTER", "UNKNOWN"), e.get("apertureMechanism").getOptions());
        assertEquals(DataFormElementType.ENTITY_SELECT, e.get("focusDrive").getType());
        assertEquals(DataFormElementType.CHECKBOX, e.get("stabilised").getType());
        assertEquals(DataFormElementType.CHECKBOX, e.get("oftenSoldAsKit").getType());
        assertEquals("lens", e.get("notes").getParentReference());
        assertEquals(List.of("Kind", "From", "To", "Text"), headers(e.get("notes")));
        assertEquals(List.of("lens", "kind", "fromYear", "toYear", "text"),
                List.copyOf(form("lensNoteForm").getElements().keySet()));
        assertEquals(2, grids.getGridData("lensForm", "notes", id("CameraLens", NIKKOR_AI_P), Map.of(), 0, 50)
                .totalCount());
    }

    @Test
    void theConverterFactorIsShownOnlyForConverters() {
        long converter = id("CameraLensModel", "lens:a-tc-1.4x-2006");
        long normal = id("CameraLensModel", ELMARIT);
        assertTrue(evaluation.evaluate("lensModelForm", converter, null, Map.of()).get("converterFactor").isVisible());
        assertFalse(evaluation.evaluate("lensModelForm", normal, null, Map.of()).get("converterFactor").isVisible());
        assertTrue(evaluation.evaluate("lensModelForm", normal, "kind", Map.of("kind", "CONVERTER"))
                .get("converterFactor").isVisible(), "reloaded on a change of kind");
    }

    @Test
    void theMasterDataGroupListsFilterSystemsHoodsAndFocusDrives() {
        assertEquals(81, viewData.getDataPaged("filterSystems", 0, 100).totalCount());
        assertEquals(1125, viewData.getDataPaged("lensHoods", 0, 25).totalCount());
        ViewDataService.PagedResult drives = viewData.getDataPaged("focusDrives", 0, 25);
        assertEquals(8, drives.totalCount());
        assertEquals("Coreless ring motor (AF-I)", drives.items().get(0).get("name"), "sorted by name");
        assertEquals(List.of("name", "kind", "size"), List.copyOf(form("filterSystemForm").getElements().keySet()));
        assertEquals(List.of("code", "note"), List.copyOf(form("lensHoodForm").getElements().keySet()));
        assertEquals(List.of("name", "note"), List.copyOf(form("focusDriveForm").getElements().keySet()));
    }

    @Test
    void anOrderCodeAFilterAPriceAndANoteAreSavedOnTheirParents() {
        long version = id("CameraLensVersion", ELMARIT + "/v3");

        DataFormData code = new DataFormData();
        code.setDataFormCode("lensVersionOrderCodeForm");
        code.setValues(new LinkedHashMap<>(Map.of("name", "11 999", "note", "test")));
        code.setParent(new ParentLink("lensVersionForm", "orderCodes", version));
        long codeId = saveService.save(code).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensModelName.class, codeId))));
        tx.executeWithoutResult(s -> {
            CameraLensModelName n = em.find(CameraLensModelName.class, codeId);
            assertEquals(version, n.getVersion().getId());
            assertEquals(ELMARIT, n.getModel().getSourceKey(), "the model from the version");
            assertEquals(CameraLensModelNameKind.CODE, n.getKind());
        });

        long series7 = tx.execute(s -> em.createQuery("select f.id from FilterSystem f where f.name = 'Series 7'", Long.class)
                .getSingleResult());
        DataFormData filter = new DataFormData();
        filter.setDataFormCode("lensVersionFilterForm");
        filter.setValues(new LinkedHashMap<>(Map.of("filterSystem", series7)));
        filter.setParent(new ParentLink("lensVersionForm", "filters", version));
        long filterId = saveService.save(filter).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensVersionFilterSystem.class, filterId))));
        assertEquals(1, grids.getGridData("lensVersionForm", "filters", version, Map.of(), 0, 50).totalCount());
        // the same filter system twice on a version: the save check reads the unique index
        // uk_camera_lens_version_filter_system and answers before the database (FB4, gridElement.md G9.8.6)
        DataFormData again = new DataFormData();
        again.setDataFormCode("lensVersionFilterForm");
        again.setValues(new LinkedHashMap<>(Map.of("filterSystem", series7)));
        again.setParent(new ParentLink("lensVersionForm", "filters", version));
        assertEquals("Duplicate: an entry with the same version and filterSystem already exists",
                assertThrows(IllegalArgumentException.class, () -> saveService.save(again)).getMessage());
        assertEquals(1, grids.getGridData("lensVersionForm", "filters", version, Map.of(), 0, 50).totalCount());

        DataFormData price = new DataFormData();
        price.setDataFormCode("lensPriceForm");
        price.setValues(new LinkedHashMap<>(Map.of("amount", 1200, "currency", "DEM", "year", 1980)));
        price.setParent(new ParentLink("lensVersionForm", "pricesNew", version));
        long priceId = saveService.save(price).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensPrice.class, priceId))));

        DataFormData late = new DataFormData();
        late.setDataFormCode("lensPriceForm");
        late.setValues(new LinkedHashMap<>(Map.of("amount", 1200, "currency", "DEM", "year", 1600)));
        late.setParent(new ParentLink("lensVersionForm", "pricesNew", version));
        String message = assertThrows(RuntimeException.class, () -> saveService.save(late)).getMessage();
        assertTrue(message.contains("Year must be between 1700"), message);

        long lens = id("CameraLens", NIKKOR_AI_P);
        DataFormData note = new DataFormData();
        note.setDataFormCode("lensNoteForm");
        note.setValues(new LinkedHashMap<>(Map.of("kind", "FINISH", "fromYear", 2001, "text", "test finish")));
        note.setParent(new ParentLink("lensForm", "notes", lens));
        long noteId = saveService.save(note).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensNote.class, noteId))));
        assertEquals(3, grids.getGridData("lensForm", "notes", lens, Map.of(), 0, 50).totalCount());
    }
}
