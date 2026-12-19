package sciens.cyrodracs.graphql;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.InputStream;
import java.util.Properties;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Pattern;

import org.junit.jupiter.api.Test;
import org.springframework.core.io.Resource;
import org.springframework.core.io.support.PathMatchingResourcePatternResolver;

/**
 * The GraphQL schema is framework-only (separation phase S3b): no type,
 * field or argument carries the simple name of a class of the application's
 * model package (setting {@code cyrodracs.app.model-package}). No Spring
 * context needed; it runs here because it needs the application's classes
 * and settings (moved out of {@code SchemaSnapshotTest} in S4c1).
 */
class SchemaFrameworkOnlyTest {

    @Test
    void schemaNamesNoClassOfTheModelPackage() throws Exception {
        String modelPackage = modelPackageSetting();
        Set<String> simpleNames = new TreeSet<>();
        Resource[] classes = new PathMatchingResourcePatternResolver()
                .getResources("classpath*:" + modelPackage.replace('.', '/') + "/**/*.class");
        for (Resource r : classes) {
            String file = r.getFilename();
            if (file != null && !file.contains("$")) {
                simpleNames.add(file.substring(0, file.length() - ".class".length()));
            }
        }
        assertFalse(simpleNames.isEmpty(), "No classes found in the model package " + modelPackage);
        GraphQLSchemaConfig config = new GraphQLSchemaConfig();
        String sdl = config.graphqlSchemaSDL(config.javaSchemaGenerator());
        Set<String> named = new TreeSet<>();
        for (String name : simpleNames) {
            if (Pattern.compile("\\b" + Pattern.quote(name) + "\\b").matcher(sdl).find()) {
                named.add(name);
            }
        }
        assertTrue(named.isEmpty(), "The GraphQL schema names classes of the model package "
                + modelPackage + " (the schema is framework-only): " + named);
    }

    /** {@code cyrodracs.app.model-package} from {@code application.properties}. */
    private static String modelPackageSetting() throws Exception {
        Properties props = new Properties();
        try (InputStream in = SchemaFrameworkOnlyTest.class.getResourceAsStream("/application.properties")) {
            assertTrue(in != null, "application.properties not on the class path");
            props.load(in);
        }
        String pkg = props.getProperty("cyrodracs.app.model-package", "").trim();
        assertFalse(pkg.isEmpty(), "Setting cyrodracs.app.model-package is empty");
        return pkg;
    }
}
