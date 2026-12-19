package sciens.cyrodracs.expression;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.ConfigIssue;
import sciens.cyrodracs.appconfig.Expression;
import sciens.cyrodracs.appconfig.ExpressionType;
import sciens.cyrodracs.expression.CompileCheckService.CompileCheckResult;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Safety net of the lens model update (lenses.md L18.19, phase P1): a
 * getter that a later phase moves or renames must fail this test, not a
 * form the user opens.
 *
 * <p>Every stored injectable expression body, the photo app's (ids below
 * 100000) and those of {@code test-config.sql} (ids from 100000), goes
 * through {@link CompileCheckService#check}. A compile check does not
 * catch a wrong entity cast; {@code photracs.model.FormRulesRunTest}
 * runs the rules on stored records for that.
 *
 * <p>The configuration integrity checker reports nothing but the one known
 * warning of the test configuration: the list view
 * {@code e2eExpressionProvider} uses a provider with an expression filter
 * (review 8).
 */
@SpringBootTest
class StoredExpressionsCompileTest {

    private static final long FIRST_TEST_CONFIG_ID = 100000L;

    /** The only configuration issue known today: code and node id. */
    private static final List<String> KNOWN_ISSUES = List.of("WARNING LIST_VIEW_EXPRESSION_FILTER 100170");

    @Autowired AppConfigStore store;
    @Autowired CompileCheckService compileCheck;

    @BeforeEach
    void reload() {
        store.reload();
    }

    private static boolean injectable(Expression e) {
        return e.getType() == ExpressionType.INJECTABLE_CLASS || e.getType() == ExpressionType.INJECTABLE_SNIPPET;
    }

    @Test
    void everyStoredExpressionBodyCompiles() {
        List<String> failures = new ArrayList<>();
        Map<String, Integer> counted = new TreeMap<>();
        for (Expression e : store.getAppConfig().getExpressions().values()) {
            if (!injectable(e)) continue;
            String part = e.getId() < FIRST_TEST_CONFIG_ID ? "app" : "test";
            counted.merge(part + " " + e.getType(), 1, Integer::sum);
            CompileCheckResult r = compileCheck.check(e.getType(), e.getBaseClass(), e.getExpression(), null);
            if (!r.valid()) failures.add(e.getCode() + " (" + e.getId() + "): " + r.errors());
        }
        assertEquals(List.of(), failures, "stored expression bodies that do not compile");
        // +10 in A3a-2 (V0031): two filters, the version rule, five version and two generation year rules;
        // -1 in A3c-2 (V0035): the rule lensVersionOfModel (the lens has no model of its own);
        // +7 in A4b (V0037): the visibility snippet lensHasShutterMount and six shutter year rules;
        // +3 in B5 (V0041): the market price rules low, high and date;
        // +3 in B1 (V0043): the lens year rules fromYear / toYear (2) replaced by the five MDT rules;
        // +4 in B2 (V0046): the snippets mountIsThread / mountIsAdapterSystem and the two adapter year rules
        // +3 in B7 (V0048): the two name year rules and modelRelationTargetValid
        // +8 in B6 (V0050): six year rules (relation, ownership, builder), companyRelationOtherValid and
        //    modelBuilderCompanyOrTextValid
        // +4 in B3 (V0052): the snippet modelIsConverter, the price year rule and the two lens note year rules
        // +1 in B8 (V0057): constructionTypeFromYearValid (the two count rules moved to the construction)
        // +2 in B10 (V0062): lensLineFromYearValid, lensLineToYearValid
        assertEquals(72, counted.getOrDefault("app INJECTABLE_CLASS", 0) + counted.getOrDefault("app INJECTABLE_SNIPPET", 0),
                "app expressions: " + counted);
        assertEquals(10, counted.getOrDefault("test INJECTABLE_CLASS", 0) + counted.getOrDefault("test INJECTABLE_SNIPPET", 0),
                "test-config expressions: " + counted);
        assertEquals(66, counted.get("app INJECTABLE_CLASS"), counted.toString());
        assertEquals(6, counted.get("app INJECTABLE_SNIPPET"), counted.toString());
    }

    /** The check this test relies on: an unknown getter in a stored body does not compile. */
    @Test
    void aBodyWithAnUnknownGetterFails() {
        Expression e = store.getAppConfig().getExpressions().get("isCameraProducerSelected");
        assertTrue(compileCheck.check(e.getType(), e.getBaseClass(), e.getExpression(), null).valid());
        String broken = e.getExpression().replace("c.getProducer()", "c.getNoSuchProducer()");
        assertNotEquals(e.getExpression(), broken);
        assertFalse(compileCheck.check(e.getType(), e.getBaseClass(), broken, null).valid());
    }

    @Test
    void theIntegrityCheckerReportsOnlyTheKnownWarning() {
        List<String> issues = store.getIssues().stream()
                .map(i -> i.severity() + " " + i.code() + " " + i.nodeId())
                .sorted().toList();
        assertEquals(KNOWN_ISSUES, issues,
                store.getIssues().stream().map(ConfigIssue::message).toList().toString());
    }
}
