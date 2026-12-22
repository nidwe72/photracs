package sciens.cyrodracs;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ApplicationContext;
import sciens.cyrodracs.testsupport.FrameworkSwitchOnCheck;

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
    public static final int ENTITY_TYPES = 45;
    public static final int REPOSITORIES = 48;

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

    /**
     * The checks shared with {@code EnableCyrodracsAloneTest} and
     * {@code PhotracsApplicationTests}: {@link FrameworkSwitchOnCheck} of the
     * framework's test support (playground phase D3) with the app's counts.
     */
    public static void assertFrameworkSwitchedOn(ApplicationContext context) {
        FrameworkSwitchOnCheck.assertSwitchedOn(context, ENTITY_TYPES, REPOSITORIES);
    }
}
