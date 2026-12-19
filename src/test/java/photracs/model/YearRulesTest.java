package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.EntityTypeRegistry;
import sciens.cyrodracs.appconfig.DataForm;
import sciens.cyrodracs.appconfig.DataFormData;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.appconfig.DataFormElementType;
import sciens.cyrodracs.appconfig.ValidityResult;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.expression.ExpressionContext;
import sciens.cyrodracs.expression.ExpressionResolver;
import sciens.cyrodracs.expression.ValidityOutcome;

import java.time.Year;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The photo app's year fields after migration V0017 (topic CW51A, phase W7;
 * validity.md, dataForms.md "Year picker"): 10 YEAR_PICKER elements with a
 * validity rule each, plus the 4 of V0020 (phase W9: the Camera Role form's
 * fromYear/toYear and the camera producer's roleFromYear/roleToYear) and
 * the 2 of V0025 (lens model update A1b: the mount form's fromYear/toYear);
 * since V0028 (lens model update A2c) the lens model form has the four dating
 * years fromEarliest, fromLatest, toEarliest, toLatest instead of year and
 * yearTo (1700 .. next year; a "to" year not before its "from"
 * year; the model's own rules are in {@link LensModelDatingFormTest}). The two locked dotted years of the cameraProducer form stay
 * INPUT_NUMBER without rules (review 4 R4-10).
 *
 * <p>Data fit (validity.md VR9): every stored record of every app form
 * passes every year rule of that form, run on the record as stored (the
 * lens model's other rules, which depend on its focal kind, are checked
 * by {@link LensModelFormTest}).
 */
@SpringBootTest
class YearRulesTest {

    /** form.element of every year picker of the app (test forms "e2e…" left out). */
    private static final List<String> YEAR_PICKERS = List.of(
            "brandOwnershipForm.fromYear", "brandOwnershipForm.toYear", // B6 (V0050)
            "cameraLensMount.fromYear", "cameraLensMount.toYear",
            "cameraProducer.roleFromYear", "cameraProducer.roleToYear",
            "cameraRoleForm.fromYear", "cameraRoleForm.toYear",
            "companyForm.closedYear", "companyForm.foundedYear",
            "companyNameForm.fromYear", "companyNameForm.toYear",
            "companyRelationForm.fromYear", "companyRelationForm.toYear", // B6 (V0050)
            "constructionTypeForm.fromYear", // B8 (V0057)
            "lensAdapterForm.fromYear", "lensAdapterForm.toYear", // B2 (V0046)
            "lensForm.fromEarliest", "lensForm.fromLatest", // B1 (V0043)
            "lensForm.toEarliest", "lensForm.toLatest",
            "lensGenerationForm.fromYear", "lensGenerationForm.toYear", // A3a-2 (V0031)
            "lensLineForm.fromYear", "lensLineForm.toYear", // B10 (V0062)
            "lensModelBuilderForm.fromYear", "lensModelBuilderForm.toYear", // B6 (V0050)
            "lensModelForm.fromEarliest", "lensModelForm.fromLatest",
            "lensModelForm.toEarliest", "lensModelForm.toLatest",
            "lensModelNameForm.fromYear", "lensModelNameForm.toYear", // B7 (V0048)
            "lensNoteForm.fromYear", "lensNoteForm.toYear", // B3 (V0052)
            "lensPriceForm.year", // B3 (V0052)
            "lensProducerForm.fromYear", "lensProducerForm.toYear",
            "lensShutterForm.fromYear", "lensShutterForm.toYear", // A4b (V0037)
            "lensShutterOptionForm.fromYear", "lensShutterOptionForm.toYear", // A4b (V0037)
            "lensVersionForm.fromEarliest", "lensVersionForm.fromLatest", // A3a-2 (V0031)
            "lensVersionForm.toEarliest", "lensVersionForm.toLatest",
            "shutterProducerForm.fromYear", "shutterProducerForm.toYear"); // A4b (V0037)

    private static final int NEXT_YEAR = Year.now().getValue() + 1;
    private static final String RANGE = "Year must be between 1700 and " + NEXT_YEAR + ".";

    @Autowired AppConfigStore store;
    @Autowired EntityTypeRegistry entityTypes;
    @Autowired ExpressionResolver expressions;
    @Autowired DataFormPersistenceService persistence;
    @Autowired DataFormSaveService saveService;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private static boolean appForm(DataForm f) {
        return !f.getCode().startsWith("e2e");
    }

    @Test
    void theAppHasThirtyYearPickersEachWithARuleAndTheLockedYearsStayNumbers() {
        Map<String, String> pickers = new TreeMap<>();
        for (DataForm f : store.getAppConfig().getDataForms().values()) {
            if (!appForm(f)) continue;
            for (DataFormElement e : f.getElements().values()) {
                if (e.getType() == DataFormElementType.YEAR_PICKER) {
                    assertNotNull(e.getValidityRule(), f.getCode() + "." + e.getCode() + " has no validity rule");
                    pickers.put(f.getCode() + "." + e.getCode(), e.getValidityRule().getExpressionRef());
                }
            }
        }
        assertEquals(YEAR_PICKERS, List.copyOf(pickers.keySet()));

        Map<String, DataFormElement> producer = store.getAppConfig().getDataForms().get("cameraProducer").getElements();
        for (String locked : List.of("foundedYear", "closedYear")) {
            assertEquals(DataFormElementType.INPUT_NUMBER, producer.get(locked).getType(), locked);
            assertNull(producer.get(locked).getValidityRule(), locked);
        }
        assertTrue(store.getIssues().stream().noneMatch(i -> pickers.values().stream().anyMatch(x -> i.toString().contains(x))),
                store.getIssues().toString());
    }

    @Test
    void everyStoredRecordPassesEveryRuleOfItsForm() {
        List<String> failures = new ArrayList<>();
        Map<String, Integer> checked = new TreeMap<>();
        for (DataForm f : store.getAppConfig().getDataForms().values()) {
            if (!appForm(f)) continue;
            List<DataFormElement> ruled = f.getElements().values().stream()
                    .filter(e -> e.getType() == DataFormElementType.YEAR_PICKER)
                    .filter(e -> e.getValidityRule() != null && e.getValidityRule().getExpressionRef() != null)
                    .toList();
            if (ruled.isEmpty()) continue;
            String entity = entityTypes.classOf(f.getEntity()).getName();
            TransactionTemplate readOnly = new TransactionTemplate(tx.getTransactionManager());
            readOnly.setReadOnly(true);
            readOnly.executeWithoutResult(s -> {
                List<?> rows = em.createQuery("select x from " + entity.substring(entity.lastIndexOf('.') + 1) + " x")
                        .getResultList();
                for (Object row : rows) {
                    ExpressionContext context = new ExpressionContext();
                    context.put("editor", row);
                    context.put("formState", Map.of());
                    for (DataFormElement e : ruled) {
                        ValidityOutcome o = expressions.resolveValidity(e.getValidityRule().getExpressionRef(), context);
                        if (!Boolean.TRUE.equals(o.valid())) {
                            failures.add(f.getCode() + "." + e.getCode() + " id "
                                    + em.getEntityManagerFactory().getPersistenceUnitUtil().getIdentifier(row)
                                    + ": " + o.valid() + " " + o.message());
                        }
                    }
                }
                checked.merge(f.getCode(), rows.size() * ruled.size(), Integer::sum);
                em.clear();
            });
        }
        assertEquals(List.of(), failures, "stored records that break a rule");
        assertEquals(Map.ofEntries(
                Map.entry("cameraLensMount", 2 * 130), // + 5 Fuji mounts (B2, V0045)
                Map.entry("cameraProducer", 2 * 15), // + the roles of Agfa and Voigtländer (B2, V0045)
                Map.entry("cameraRoleForm", 2 * 15),
                Map.entry("lensAdapterForm", 0), // B2 (V0046): no adapter stored yet
                Map.entry("lensModelNameForm", 2 * 1147), // B7 (V0048): 579 names, + 568 order codes (B3, V0051)
                Map.entry("lensNoteForm", 2 * 1214), // B3 (V0051 / V0052)
                Map.entry("lensPriceForm", 62),
                Map.entry("companyForm", 2 * 454), // + 123 new companies (B6, V0049), + 5 (B6b, V0054)
                Map.entry("companyNameForm", 2 * 867),
                Map.entry("companyRelationForm", 2 * 313), // B6 (V0049 / V0050), B6b (V0054)
                Map.entry("brandOwnershipForm", 2 * 10),
                Map.entry("lensModelBuilderForm", 2 * 321),
                Map.entry("lensForm", 4 * 14049), // the four dating years since B1 (V0043); lenses of B3 (V0051)
                Map.entry("lensModelForm", 4 * 7999), // + 210 new models (B1, V0042)
                Map.entry("lensProducerForm", 2 * 322),
                Map.entry("lensVersionForm", 4 * 9252), // + 1,253 versions (B3, V0051)
                Map.entry("lensGenerationForm", 2 * 141), // + 16 generations (B2, V0045)
                Map.entry("constructionTypeForm", 53), // the construction types (B8, V0056 / V0057)
                Map.entry("lensLineForm", 2 * 382), // the lines (B10, V0061 / V0062)
                Map.entry("lensShutterForm", 2 * 7), // + 6 shutters (B4, V0053)
                Map.entry("lensShutterOptionForm", 2 * 833), // + 201 (B3, V0051, SO), + 7 (B4, V0053)
                Map.entry("shutterProducerForm", 2 * 4)), // the last three since A4b (V0037); + 3 roles (B4)
                checked, "rule runs per form");
    }

    // ── the rules on the check path ───────────────────────────────────

    private Map<String, String> check(String form, Long id, Object... kv) {
        Map<String, Object> values = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) values.put((String) kv[i], kv[i + 1]);
        DataFormData d = new DataFormData();
        d.setDataFormCode(form);
        d.setEntityId(id);
        d.setValues(values);
        Map<String, String> out = new LinkedHashMap<>();
        for (ValidityResult r : persistence.check(d)) out.put(r.getElement(), r.getMessage());
        return out;
    }

    private long anyId(String entity, String where) {
        return tx.execute(s -> em.createQuery("select x.id from " + entity + " x where " + where, Long.class)
                .setMaxResults(1).getSingleResult());
    }

    @Test
    void aYearOutsideTheRangeGivesTheMessageWithNextYear() {
        long company = anyId("PhotoEquipmentCompany", "x.foundedYear is not null and x.closedYear is null");
        assertEquals(Map.of(), check("companyForm", company, "foundedYear", 1700));
        assertEquals(Map.of(), check("companyForm", company, "foundedYear", NEXT_YEAR));
        assertEquals(Map.of("foundedYear", RANGE), check("companyForm", company, "foundedYear", 1699));
        assertEquals(Map.of("foundedYear", RANGE), check("companyForm", company, "foundedYear", NEXT_YEAR + 1));

        long model = anyId("CameraLensModel", "x.fromEarliest is not null and x.toLatest is null");
        assertEquals(Map.of("toLatest", RANGE), check("lensModelForm", model, "toLatest", 1650));
    }

    @Test
    void aToYearBeforeItsFromYearGivesTheMessageWithTheFromLabel() {
        long company = anyId("PhotoEquipmentCompany", "x.foundedYear is not null");
        assertEquals(Map.of("closedYear", "Must not be before foundedYear."),
                check("companyForm", company, "foundedYear", 1950, "closedYear", 1949));
        assertEquals(Map.of(), check("companyForm", company, "foundedYear", 1950, "closedYear", 1950));

        long name = anyId("CompanyName", "x.fromYear is not null");
        assertEquals(Map.of("toYear", "Must not be before fromYear."),
                check("companyNameForm", name, "fromYear", 1990, "toYear", 1980));
        long producer = anyId("CameraLensProducer", "x.fromYear is not null");
        assertEquals(Map.of("toYear", "Must not be before fromYear."),
                check("lensProducerForm", producer, "fromYear", 1990, "toYear", 1980));
        long lens = anyId("CameraLens", "x.id is not null");
        assertEquals(Map.of("toLatest", "Must not be before fromEarliest."),
                check("lensForm", lens, "fromEarliest", 1990, "toLatest", 1980));
        assertEquals(Map.of("fromLatest", "Must not be before fromEarliest."),
                check("lensForm", lens, "fromEarliest", 1990, "fromLatest", 1980));
        long mount = anyId("CameraLensMount", "x.fromYear is not null");
        assertEquals(Map.of("toYear", "Must not be before fromYear."),
                check("cameraLensMount", mount, "fromYear", 1990, "toYear", 1980));
        assertEquals(Map.of("fromYear", RANGE), check("cameraLensMount", mount, "fromYear", 1699));
        long model = anyId("CameraLensModel", "x.fromEarliest is not null and x.toEarliest is null");
        assertEquals(Map.of("fromLatest", "Must not be before fromEarliest."),
                check("lensModelForm", model, "fromEarliest", 1990, "fromLatest", 1980));
        // only "to" empty or only "from" empty: fine
        assertEquals(Map.of(), check("lensModelForm", model, "fromEarliest", 1990, "fromLatest", null));
        assertEquals(Map.of(), check("lensModelForm", model, "fromEarliest", null, "fromLatest", 1980));
    }

    @Test
    void saveRefusesAWrongYear() {
        long company = anyId("PhotoEquipmentCompany", "x.foundedYear is not null");
        DataFormData d = new DataFormData();
        d.setDataFormCode("companyForm");
        d.setEntityId(company);
        d.setValues(new LinkedHashMap<>(Map.of("foundedYear", 1600)));
        String refusal = assertThrows(IllegalArgumentException.class, () -> saveService.save(d)).getMessage();
        assertEquals("Field 'foundedYear': " + RANGE, refusal);
    }
}
