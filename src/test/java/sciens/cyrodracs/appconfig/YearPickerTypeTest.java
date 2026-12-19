package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.graphql.ExecutionGraphQlResponse;
import org.springframework.graphql.ExecutionGraphQlService;
import org.springframework.graphql.support.DefaultExecutionGraphQlRequest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import photracs.model.CameraLensModel;
import photracs.model.CameraLensModelRepository;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The element type YEAR_PICKER (FC3, `dataForms.md`) on the test form
 * e2eYearPicker of test-config.sql (lens models; e2eYPYear with the year
 * rule 1700..2100 of e2eValidity; bound to fromEarliest since lens model
 * update A2c). The type is read from the
 * configuration and sent to the frontend; the picker has no range of its
 * own (only the rule gives a message) and its value is a whole number.
 */
@SpringBootTest
class YearPickerTypeTest {

    @Autowired AppConfigStore store;
    @Autowired ExecutionGraphQlService graphQl;
    @Autowired DataFormPersistenceService persistence;
    @Autowired DataFormSaveService saveService;
    @Autowired CameraLensModelRepository models;
    @Autowired TransactionTemplate tx;

    private static DataFormData form(Map<String, Object> values) {
        DataFormData d = new DataFormData();
        d.setDataFormCode("e2eYearPicker");
        d.setEntityId(1L);
        d.setValues(new LinkedHashMap<>(values));
        return d;
    }

    /** The message of the year field ("" for none); year to stays as stored (2018). */
    private String check(Object year) {
        for (ValidityResult r : persistence.check(form(Map.of("e2eYPYear", year)))) {
            if ("e2eYPYear".equals(r.getElement())) return r.getMessage();
        }
        return "";
    }

    @Test
    void theTypeIsReadAndHasNoProblem() {
        DataFormElement year = store.getAppConfig().getDataForms().get("e2eYearPicker").getElements().get("e2eYPYear");
        assertEquals(DataFormElementType.YEAR_PICKER, year.getType());
        assertNull(year.getBindingProblem());
        assertTrue(store.getIssues().stream().noneMatch(i -> i.toString().contains("e2eYearPicker")),
                store.getIssues().toString());
    }

    @Test
    @SuppressWarnings("unchecked")
    void theTypeIsAFieldOfTheConfigurationQuery() {
        var request = new DefaultExecutionGraphQlRequest(
                "{ appConfig { dataForms { code elements { code type } } } }",
                null, Map.of(), Map.of(), "year-picker", Locale.ENGLISH);
        ExecutionGraphQlResponse response = graphQl.execute(request).block();
        assertNotNull(response);
        assertTrue(response.getErrors().isEmpty(), response.getErrors().toString());
        List<Map<String, Object>> forms = response.field("appConfig.dataForms").getValue();
        Map<String, Object> f = forms.stream().filter(x -> "e2eYearPicker".equals(x.get("code"))).findFirst().orElseThrow();
        Map<String, Object> year = ((List<Map<String, Object>>) f.get("elements")).stream()
                .filter(e -> "e2eYPYear".equals(e.get("code"))).findFirst().orElseThrow();
        assertEquals("YEAR_PICKER", year.get("type"));
    }

    @Test
    void noRangeOfItsOwnOnlyTheRuleGivesAMessage() {
        assertEquals("", check(1932), "the producer's first year");
        assertEquals("", check(2100));
        assertEquals("Year must be between 1700 and 2100.", check(1699));
        assertEquals("Year must be between 1700 and 2100.", check(2101));
        assertEquals("whole number expected", check("1999.5"));
    }

    @Test
    void aYearIsSavedAsAWholeNumber() {
        Integer before = models.findById(1L).orElseThrow().getFromEarliest();
        try {
            saveService.save(form(Map.of("e2eYPYear", 2015)));
            assertEquals(2015, models.findById(1L).orElseThrow().getFromEarliest());
        } finally {
            tx.executeWithoutResult(s -> {
                CameraLensModel m = models.findById(1L).orElseThrow();
                m.setFromEarliest(before);
                models.save(m);
            });
        }
    }
}
