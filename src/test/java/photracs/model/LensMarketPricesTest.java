package photracs.model;

import jakarta.persistence.EntityManager;
import jakarta.persistence.PersistenceException;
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
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.EntitySelectService;
import sciens.cyrodracs.appconfig.service.GridDataService;
import sciens.cyrodracs.appconfig.service.ViewDataService;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Used-market prices, lens model update phase B5 (migrations V0040 / V0041;
 * lenses.md L18.13, L18.16, L18.19 B5; decisions MU, XF P6, UN): the data the
 * importer stored from knowhowAi lens-prices (3,766 prices on the model, one
 * Source per thelensdb page, 272 version texts), the price table on the
 * model form with its row form and rules, and the Sources list in its own
 * menu group before Cameras. Real rows of the snapshot: model 2361
 * "Elmarit-R 35 mm f/2,8" with one price 300–550 USD (a variant entry, so
 * with version text), model 1 "1 Nikkor 10 mm f/2.8". Saved records are
 * deleted again.
 */
@SpringBootTest
class LensMarketPricesTest {

    private static final long ELMARIT = 2361L;
    private static final long NIKKOR = 1L;

    @Autowired AppConfigStore store;
    @Autowired DataFormSaveService saveService;
    @Autowired EntitySelectService selects;
    @Autowired GridDataService grids;
    @Autowired ViewDataService views;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private DataForm form(String code) {
        return store.getAppConfig().getDataForms().get(code);
    }

    private long count(String jpql) {
        return tx.execute(s -> em.createQuery(jpql, Long.class).getSingleResult());
    }

    private static List<String> headers(DataFormElement grid) {
        return grid.getTableColumns().stream().map(TableColumn::getHeader).toList();
    }

    private static List<String> keys(DataFormElement grid) {
        return grid.getTableColumns().stream().map(TableColumn::getKey).toList();
    }

    // ── the data of V0040 ─────────────────────────────────────────

    @Test
    void theImportStoredOnePricePerEntryOfAPhotracsModel() {
        // 3,766 of V0040 + the 109 of the models new in B1 (V0044)
        assertEquals(3875, count("select count(p) from CameraLensMarketPrice p"));
        assertEquals(3875, count("select count(distinct p.model) from CameraLensMarketPrice p"));
        assertEquals(278, count("select count(p) from CameraLensMarketPrice p where p.versionText is not null"));
        assertEquals(0, count("select count(p) from CameraLensMarketPrice p where p.source is null"
                + " or p.low > p.high or p.currency <> 'USD'"));
        assertEquals(3874, count("select count(distinct p.source) from CameraLensMarketPrice p"));
        assertEquals(2, count("select count(p) from CameraLensMarketPrice p"
                + " where p.source.link = 'https://thelensdb.com/lenses/kaleinar-5n-100mm-f28-mc'"),
                "one page, two models, one source");
    }

    @Test
    void aPriceRoundTripsAndTheDatabaseRefusesOneWithoutModelOrCurrency() {
        tx.executeWithoutResult(s -> {
            CameraLensMarketPrice p = em.createQuery(
                    "select p from CameraLensMarketPrice p where p.model.id = :m", CameraLensMarketPrice.class)
                    .setParameter("m", ELMARIT).getSingleResult();
            assertEquals(300, p.getLow());
            assertEquals(550, p.getHigh());
            assertEquals("USD", p.getCurrency());
            assertEquals("2026-12-07", p.getPriceDate());
            assertEquals("Leitz Wetzlar Elmarit-R 35mm F/2.8 [III]", p.getVersionText());
            assertEquals(SourceKind.DATABASE, p.getSource().getKind());
            assertEquals("url:" + p.getSource().getLink(), p.getSource().getSourceKey());
            assertThrows(PersistenceException.class, () -> em.createNativeQuery(
                    "insert into camera_lens_market_price (low, high, currency) values (1, 2, 'USD')").executeUpdate());
            assertThrows(PersistenceException.class, () -> em.createNativeQuery(
                    "insert into camera_lens_market_price (model_id, low, high) values (1, 1, 2)").executeUpdate());
            s.setRollbackOnly();
        });
    }

    // ── configuration of V0041 ────────────────────────────────────

    @Test
    void theModelFormEndsWithThePriceTable() {
        Map<String, DataFormElement> e = form("lensModelForm").getElements();
        List<String> order = List.copyOf(e.keySet());
        assertEquals("marketPrices", order.get(order.size() - 1));
        DataFormElement prices = e.get("marketPrices");
        assertEquals(DataFormElementType.GRID, prices.getType());
        assertEquals("model", prices.getParentReference());
        assertEquals("lensMarketPriceForm", prices.getDataFormRef());
        assertEquals(List.of("Date", "Low", "High", "Currency", "Version", "Source"), headers(prices));
        assertEquals(List.of("priceDate", "low", "high", "currency", "versionText", "source.title"), keys(prices));
    }

    @Test
    void thePriceFormHasTheModelTheRangeTheDateAndAnOptionalSource() {
        DataForm f = form("lensMarketPriceForm");
        assertEquals("CAMERA_LENS_MARKET_PRICE", f.getEntity());
        Map<String, DataFormElement> e = f.getElements();
        assertEquals(List.of("model", "low", "high", "currency", "priceDate", "versionText", "source"),
                List.copyOf(e.keySet()));
        for (String m : List.of("model", "low", "high", "currency")) assertTrue(e.get(m).isMandatory(), m);
        assertFalse(e.get("source").isMandatory());
        assertEquals(DataFormElementType.ENTITY_SELECT, e.get("source").getType());
        assertEquals("marketPriceHighValid", e.get("high").getValidityRule().getExpressionRef());
        assertEquals("marketPriceDateValid", e.get("priceDate").getValidityRule().getExpressionRef());
    }

    @Test
    void theSourcesListHasItsOwnGroupBeforeCameras() {
        List<String> groups = store.getAppConfig().getViewTree().values().stream().map(v -> v.getCode())
                .filter(c -> !"e2e".equals(c)).toList(); // e2e: the test-config views
        assertEquals(List.of("grpLenses", "grpMounts", "grpCompanies", "grpConstruction", "grpSources", "grpMasterData",
                "grpCameras"), groups, "Master data since B3 (V0052), Construction since B8 (V0057)");
        var sources = store.getAppConfig().getViewTree().values().stream()
                .filter(v -> "grpSources".equals(v.getCode())).findFirst().orElseThrow();
        assertEquals(List.of("sources"), sources.getChildren().stream().map(v -> v.getCode()).toList());
        var cameras = store.getAppConfig().getViewTree().values().stream()
                .filter(v -> "grpCameras".equals(v.getCode())).findFirst().orElseThrow();
        assertEquals(4, cameras.getChildren().size());
        assertEquals(List.of("title", "author", "link", "kind"), List.copyOf(form("sourceForm").getElements().keySet()));
        assertEquals(List.of("BOOK", "ALMANAC", "CATALOGUE", "DEALER", "EXHIBITION", "WEBSITE", "DATABASE",
                "OWN_OBSERVATION"), form("sourceForm").getElements().get("kind").getOptions());
    }

    @Test
    void theNewConfigurationHasNoIssues() {
        List<String> codes = List.of("lensMarketPriceForm", "sourceForm", "grpSources", "marketPricesOfModel",
                "allSources", "sourceCaption", "marketPriceLowValid", "marketPriceHighValid", "marketPriceDateValid",
                "marketPrices");
        assertTrue(store.getIssues().stream().noneMatch(i -> codes.stream().anyMatch(c -> i.toString().contains(c))),
                store.getIssues().toString());
    }

    // ── tables and lists ──────────────────────────────────────────

    @Test
    void theModelShowsItsPriceAndTheSourcesListAllPages() {
        GridDataService.GridPagedResult rows = grids.getGridData("lensModelForm", "marketPrices", NIKKOR, Map.of(), 0, 50);
        assertEquals(1, rows.totalCount());
        Map<String, Object> row = rows.items().get(0);
        assertEquals(115, ((Number) row.get("low")).intValue());
        assertEquals(400, ((Number) row.get("high")).intValue());
        assertEquals("2026-12-04", row.get("priceDate"));
        assertEquals("Nikon 1 Nikkor AW 10mm f/2.8", row.get("source.title"));
        assertEquals(3874, views.getDataPaged("sources", 0, 10).totalCount());
        long source = tx.execute(s -> em.createQuery(
                "select p.source.id from CameraLensMarketPrice p where p.model.id = :m", Long.class)
                .setParameter("m", NIKKOR).getSingleResult());
        assertEquals("Nikon 1 Nikkor AW 10mm f/2.8", selects.renderOne("allSources", "sourceCaption", source).orElseThrow());
    }

    // ── adding a price on the model form ──────────────────────────

    private DataFormData price(Map<String, Object> values) {
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensMarketPriceForm");
        d.setValues(new LinkedHashMap<>(values));
        d.setParent(new ParentLink("lensModelForm", "marketPrices", ELMARIT));
        return d;
    }

    @Test
    void aPriceIsAddedOnTheModelAndTheRulesRefuseBadValues() {
        long id = saveService.save(price(Map.of("low", 250, "high", 400, "currency", "EUR",
                "priceDate", "2026-12-17", "versionText", "Version II"))).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensMarketPrice.class, id))));
        tx.executeWithoutResult(s -> {
            CameraLensMarketPrice p = em.find(CameraLensMarketPrice.class, id);
            assertEquals(ELMARIT, p.getModel().getId());
            assertEquals("EUR", p.getCurrency());
            assertNull(p.getSource());
        });
        assertEquals(2, grids.getGridData("lensModelForm", "marketPrices", ELMARIT, Map.of(), 0, 50).totalCount());

        String below = assertThrows(RuntimeException.class, () -> saveService.save(price(Map.of(
                "low", 400, "high", 300, "currency", "USD")))).getMessage();
        assertTrue(below.contains("Must not be below low."), below);
        String date = assertThrows(RuntimeException.class, () -> saveService.save(price(Map.of(
                "low", 1, "high", 2, "currency", "USD", "priceDate", "2026-02-30")))).getMessage();
        assertTrue(date.contains("Must be a date YYYY-MM-DD."), date);
        String negative = assertThrows(RuntimeException.class, () -> saveService.save(price(Map.of(
                "low", -1, "high", 2, "currency", "USD")))).getMessage();
        assertTrue(negative.contains("Must be 0 or more."), negative);
    }
}
