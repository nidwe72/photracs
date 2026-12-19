package sciens.cyrodracs.graphql;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.graphql.ExecutionGraphQlResponse;
import org.springframework.graphql.ExecutionGraphQlService;
import org.springframework.graphql.support.DefaultExecutionGraphQlRequest;
import sciens.cyrodracs.appconfig.EntityTypeRegistry;
import sciens.cyrodracs.expression.InjectableSourceBuilder;

import java.util.Locale;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The query expressionImports serves the import lines the expressions are
 * compiled with, incl. the model package of the setting (separation phase S3a).
 */
@SpringBootTest
class ExpressionImportsQueryTest {

    @Autowired ExecutionGraphQlService graphQl;
    @Autowired InjectableSourceBuilder sourceBuilder;
    @Autowired EntityTypeRegistry registry;

    @Test
    void expressionImportsServesTheScaffoldImports() {
        var request = new DefaultExecutionGraphQlRequest(
                "{ expressionImports }", null, null, null, "expressionImports1", Locale.ROOT);
        ExecutionGraphQlResponse response = graphQl.execute(request).block();
        assertNotNull(response);
        assertTrue(response.getErrors().isEmpty(), response.getErrors().toString());
        String imports = (String) ((java.util.Map<?, ?>) response.getData()).get("expressionImports");
        assertEquals(sourceBuilder.importsDisplay(), imports);
        assertEquals(String.join("\n",
                "import sciens.cyrodracs.expression.*;",
                "import sciens.cyrodracs.appconfig.*;",
                "import " + registry.modelPackage() + ".*;",
                "import java.util.*;",
                "import java.time.*;"), imports);
    }
}
