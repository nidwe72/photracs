package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.EntityTypeRegistry;
import sciens.cyrodracs.appconfig.DataForm;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.expression.ExpressionContext;
import sciens.cyrodracs.expression.ExpressionResolver;
import sciens.cyrodracs.expression.ValidityOutcome;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Safety net of the lens model update (lenses.md L18.19, phase P1): every
 * validity, visibility and editability rule of every app form runs once on
 * one stored record of the form's entity. A rule body compiles even when
 * it casts the editor to the wrong entity (a {@code (CameraLensModel)}
 * cast left on {@code lensForm}); it fails only when it runs, so this test
 * runs it. Generalizes {@link YearRulesTest#everyStoredRecordPassesEveryRuleOfItsForm},
 * which runs only the year rules, on every record.
 *
 * <p>A rule passes here when it runs without an exception and decides
 * (gives true or false); whether the stored record is valid is
 * {@link YearRulesTest}'s and {@link LensModelFormTest}'s question.
 */
@SpringBootTest
class FormRulesRunTest {

    @Autowired AppConfigStore store;
    @Autowired EntityTypeRegistry entityTypes;
    @Autowired ExpressionResolver expressions;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    @Test
    void everyRuleOfEveryAppFormRunsOnAStoredRecord() {
        store.reload();
        List<String> failures = new ArrayList<>();
        Map<String, Integer> ran = new TreeMap<>();
        TransactionTemplate readOnly = new TransactionTemplate(tx.getTransactionManager());
        readOnly.setReadOnly(true);
        for (DataForm f : store.getAppConfig().getDataForms().values()) {
            if (f.getCode().startsWith("e2e") || f.getEntity() == null) continue;
            List<DataFormElement> ruled = f.getElements().values().stream()
                    .filter(FormRulesRunTest::hasRule).toList();
            if (ruled.isEmpty()) continue;
            String entity = entityTypes.classOf(f.getEntity()).getName();
            readOnly.executeWithoutResult(s -> {
                List<?> rows = em.createQuery("select x from " + entity.substring(entity.lastIndexOf('.') + 1)
                        + " x order by x.id").setMaxResults(1).getResultList();
                Object editor;
                if (rows.isEmpty()) {
                    // a table filled only by hand (e.g. the adapters of B2, V0045): the rules
                    // run on a new, unsaved record instead
                    try {
                        editor = Class.forName(entity).getDeclaredConstructor().newInstance();
                    } catch (ReflectiveOperationException ex) {
                        failures.add(f.getCode() + ": no stored record of " + entity + " and no new one: " + ex);
                        return;
                    }
                } else {
                    editor = rows.get(0);
                }
                ExpressionContext context = new ExpressionContext();
                context.put("editor", editor);
                context.put("formState", Map.of());
                for (DataFormElement e : ruled) {
                    String where = f.getCode() + "." + e.getCode();
                    if (e.getValidityRule() != null && e.getValidityRule().getExpressionRef() != null) {
                        run(failures, ran, f, where + " validity", () -> {
                            ValidityOutcome o = expressions.resolveValidity(e.getValidityRule().getExpressionRef(), context);
                            return o == null ? null : o.valid();
                        });
                    }
                    if (e.getVisibilityRule() != null && e.getVisibilityRule().getExpressionRef() != null) {
                        run(failures, ran, f, where + " visibility",
                                () -> expressions.resolveBoolean(e.getVisibilityRule().getExpressionRef(), context));
                    }
                    if (e.getEditabilityRule() != null && e.getEditabilityRule().getExpressionRef() != null) {
                        run(failures, ran, f, where + " editability",
                                () -> expressions.resolveBoolean(e.getEditabilityRule().getExpressionRef(), context));
                    }
                }
                em.clear();
            });
        }
        assertEquals(List.of(), failures, "rules that do not run on a stored record");
        assertFalse(ran.isEmpty(), "no rule ran");
        assertTrue(ran.containsKey("lensForm") && ran.containsKey("lensModelForm") && ran.containsKey("camera"),
                "rules run per form: " + ran);
    }

    private static boolean hasRule(DataFormElement e) {
        return (e.getValidityRule() != null && e.getValidityRule().getExpressionRef() != null)
                || (e.getVisibilityRule() != null && e.getVisibilityRule().getExpressionRef() != null)
                || (e.getEditabilityRule() != null && e.getEditabilityRule().getExpressionRef() != null);
    }

    private static void run(List<String> failures, Map<String, Integer> ran, DataForm f, String what,
                            java.util.function.Supplier<Boolean> rule) {
        try {
            Boolean decided = rule.get();
            if (decided == null) failures.add(what + ": no result");
        } catch (RuntimeException ex) {
            failures.add(what + ": " + ex);
        }
        ran.merge(f.getCode(), 1, Integer::sum);
    }
}
