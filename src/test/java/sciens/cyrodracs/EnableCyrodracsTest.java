package sciens.cyrodracs;

import graphql.GraphQL;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.autoconfigure.AutoConfigurationPackages;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ApplicationContext;
import org.springframework.data.repository.Repository;
import org.springframework.graphql.execution.GraphQlSource;
import sciens.cyrodracs.appconfig.EntityTypeRegistry;

import javax.sql.DataSource;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The framework switched on by {@link EnableCyrodracs} (separation phase
 * S4b1, R5-QA), in the framework tests' context: the test-only boot class
 * {@link CyrodracsTestApplication} in the framework package carries
 * {@code @EnableAutoConfiguration} and {@code @EnableCyrodracs}, so the
 * framework package is registered twice; that must give the same single
 * beans. The application's context ({@code photracs.PhotracsApplication}) is
 * checked by {@code photracs.PhotracsApplicationTests}, a boot class outside
 * both packages by {@code sciens.enablecheck.EnableCyrodracsAloneTest}
 * (separation phase S4b2).
 */
@SpringBootTest
public class EnableCyrodracsTest {

    /** The app's entity types (model package) and the Spring Data repositories (45 app + 3 framework). */
    static final int ENTITY_TYPES = 45;
    static final int REPOSITORIES = 48;

    @Autowired ApplicationContext context;

    @Test
    void frameworkIsSwitchedOnOnce() {
        assertFrameworkSwitchedOn(context);
    }

    @Test
    void aPackageInsideAnotherIsLeftOut() {
        // a boot class in the framework package with the model package below it (until S4b2)
        assertArrayEquals(new String[]{"sciens.cyrodracs"}, CyrodracsPackagesRegistrar.packagesToRegister(
                List.of("sciens.cyrodracs", "sciens.cyrodracs.model"),
                List.of("sciens.cyrodracs", "sciens.cyrodracs", "sciens.cyrodracs.model")));
        // an app whose boot class lies above its model package (as PhotracsApplication)
        assertArrayEquals(new String[]{"sciens.cyrodracs"}, CyrodracsPackagesRegistrar.packagesToRegister(
                List.of("sciens.cyrodracs", "com.example.model"),
                List.of("com.example", "sciens.cyrodracs", "com.example.model")));
        // a boot class in the framework package, model elsewhere (as CyrodracsTestApplication)
        assertArrayEquals(new String[]{"sciens.cyrodracs", "com.example.model"},
                CyrodracsPackagesRegistrar.packagesToRegister(
                        List.of("sciens.cyrodracs", "com.example.model"),
                        List.of("sciens.cyrodracs", "sciens.cyrodracs", "com.example.model")));
        // boot class elsewhere: both packages registered
        assertArrayEquals(new String[]{"sciens.cyrodracs", "com.example.model"},
                CyrodracsPackagesRegistrar.packagesToRegister(
                        List.of("sciens.cyrodracs", "com.example.model"),
                        List.of("org.boot", "sciens.cyrodracs", "com.example.model")));
    }

    private static boolean covered(List<String> packages, String pkg) {
        return packages.stream().anyMatch(p -> pkg.equals(p) || pkg.startsWith(p + "."));
    }

    /** The checks shared with {@code EnableCyrodracsAloneTest}. */
    public static void assertFrameworkSwitchedOn(ApplicationContext context) {
        EntityTypeRegistry registry = context.getBean(EntityTypeRegistry.class);

        List<String> packages = AutoConfigurationPackages.get(context.getAutowireCapableBeanFactory());
        assertTrue(covered(packages, CyrodracsConfiguration.FRAMEWORK_PACKAGE), packages.toString());
        assertTrue(covered(packages, registry.modelPackage()), packages.toString());
        // Spring Data scans each package on its own: nested or repeated packages would give repositories twice
        for (String p : packages) {
            assertEquals(1, packages.stream().filter(q -> q.equals(p) || p.startsWith(q + ".")).count(),
                    "package " + p + " registered twice or inside another: " + packages);
        }

        assertEquals(ENTITY_TYPES, registry.names().size(), registry.names().toString());

        String[] repositories = context.getBeanNamesForType(Repository.class);
        assertEquals(REPOSITORIES, repositories.length, String.join(", ", repositories));

        assertEquals(1, context.getBeanNamesForType(DataSource.class).length,
                String.join(", ", context.getBeanNamesForType(DataSource.class)));
        assertEquals(1, context.getBeanNamesForType(GraphQlSource.class).length,
                String.join(", ", context.getBeanNamesForType(GraphQlSource.class)));
        // the framework's own GraphQlSource (generated SDL), not Boot's
        GraphQL graphQl = context.getBean(GraphQlSource.class).graphQl();
        assertNotNull(graphQl.getGraphQLSchema().getQueryType().getFieldDefinition("entityTypeNames"));
    }
}
