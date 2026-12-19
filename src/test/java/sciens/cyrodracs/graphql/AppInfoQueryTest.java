package sciens.cyrodracs.graphql;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.graphql.ExecutionGraphQlResponse;
import org.springframework.graphql.ExecutionGraphQlService;
import org.springframework.graphql.support.DefaultExecutionGraphQlRequest;

import java.util.Locale;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/** The query appInfo serves the setting cyrodracs.app.name (QF2, separation phase S4a). */
@SpringBootTest
class AppInfoQueryTest {

    @Autowired ExecutionGraphQlService graphQl;

    @Test
    void appInfoServesTheConfiguredAppName() {
        var request = new DefaultExecutionGraphQlRequest(
                "{ appInfo { name } }", null, null, null, "appInfo1", Locale.ROOT);
        ExecutionGraphQlResponse response = graphQl.execute(request).block();
        assertNotNull(response);
        assertTrue(response.getErrors().isEmpty(), response.getErrors().toString());
        Map<String, Object> data = response.getData();
        @SuppressWarnings("unchecked")
        Map<String, Object> appInfo = (Map<String, Object>) data.get("appInfo");
        assertEquals("photracs", appInfo.get("name"));
    }
}
