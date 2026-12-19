package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.graphql.ExecutionGraphQlResponse;
import org.springframework.graphql.ExecutionGraphQlService;
import org.springframework.graphql.support.DefaultExecutionGraphQlRequest;

import java.util.List;
import java.util.Locale;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * A SELECT or RADIO_GROUP bound to an enum attribute gets the enum's
 * constants as its options (FC2, `dataForms.md`), on the test forms of
 * test-config.sql: the SELECT e2eSegment (Camera.photoEquipmentMarketSegment)
 * and the RADIO_GROUP e2eCertainty (CameraLens.mountCertainty). Other
 * elements get none.
 */
@SpringBootTest
class EnumOptionsTest {

    @Autowired AppConfigStore store;
    @Autowired ExecutionGraphQlService graphQl;

    private DataFormElement element(String form, String code) {
        return store.getAppConfig().getDataForms().get(form).getElements().get(code);
    }

    @Test
    void aSelectAndARadioGroupBoundToAnEnumGetItsConstants() {
        assertEquals(List.of("ENTRY_LEVEL", "ENTHUSIAST", "PROSUMER", "PROFESSIONAL"),
                element("e2eFields", "e2eSegment").getOptions());
        assertEquals(List.of("SURE", "PROBABLE", "GUESSED", "UNKNOWN"),
                element("e2eLensFields", "e2eCertainty").getOptions());
    }

    @Test
    void otherElementsGetNoOptions() {
        assertEquals(List.of(), element("e2eFields", "e2eName").getOptions(), "text field");
        assertEquals(List.of(), element("e2eFields", "e2eProducer").getOptions(), "entity select");
    }

    @Test
    @SuppressWarnings("unchecked")
    void theOptionsAreAFieldOfTheConfigurationQuery() {
        var request = new DefaultExecutionGraphQlRequest(
                "{ appConfig { dataForms { code elements { code options } } } }",
                null, Map.of(), Map.of(), "enum-options", Locale.ENGLISH);
        ExecutionGraphQlResponse response = graphQl.execute(request).block();
        assertNotNull(response);
        assertTrue(response.getErrors().isEmpty(), response.getErrors().toString());
        List<Map<String, Object>> forms = response.field("appConfig.dataForms").getValue();
        Map<String, Object> form = forms.stream().filter(f -> "e2eLensFields".equals(f.get("code")))
                .findFirst().orElseThrow();
        Map<String, Object> radio = ((List<Map<String, Object>>) form.get("elements")).stream()
                .filter(e -> "e2eCertainty".equals(e.get("code"))).findFirst().orElseThrow();
        assertEquals(List.of("SURE", "PROBABLE", "GUESSED", "UNKNOWN"), radio.get("options"));
    }
}
