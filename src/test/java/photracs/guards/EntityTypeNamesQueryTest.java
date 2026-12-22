package photracs.guards;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.graphql.ExecutionGraphQlResponse;
import org.springframework.graphql.ExecutionGraphQlService;
import org.springframework.graphql.support.DefaultExecutionGraphQlRequest;
import sciens.cyrodracs.appconfig.EntityTypeRegistry;

import java.util.List;
import java.util.Locale;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * photracs' guard of a split class (playground phase D6b, model v5 4.5): the
 * query entityTypeNames serves the photo app's types to the config editor,
 * {@code SOURCE_KEY_HISTORY} included (EK). The query itself (alphabetical,
 * equal to the registry) is tested in the demo
 * ({@code sciens.cyrodracs.graphql.EntityTypeNamesQueryTest} in
 * {@code cyrodracs_demo}). Runs in the app's context.
 */
@SpringBootTest
class EntityTypeNamesQueryTest {

    @Autowired ExecutionGraphQlService graphQl;
    @Autowired EntityTypeRegistry registry;

    @SuppressWarnings("unchecked")
    private List<String> fetch() {
        var request = new DefaultExecutionGraphQlRequest(
                "{ entityTypeNames }", null, null, null, "entityTypeNames1", Locale.ROOT);
        ExecutionGraphQlResponse response = graphQl.execute(request).block();
        assertNotNull(response);
        assertTrue(response.getErrors().isEmpty(), response.getErrors().toString());
        return (List<String>) response.<Map<String, Object>>getData().get("entityTypeNames");
    }

    @Test
    void theAppsNamesAreServedWithSourceKeyHistory() {
        List<String> names = fetch();
        assertEquals(registry.names(), names);
        assertTrue(names.contains("SOURCE_KEY_HISTORY"));
    }
}
