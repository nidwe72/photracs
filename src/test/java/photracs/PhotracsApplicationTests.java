package photracs;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ApplicationContext;
import sciens.cyrodracs.testsupport.FrameworkSwitchOnCheck;

/**
 * The application's own context ({@link PhotracsApplication}, separation phase
 * S4b2): it starts, and the framework is switched on once
 * ({@link FrameworkSwitchOnCheck} of the framework's test support, with the
 * app's counts). photracs' guard of the split class {@code EnableCyrodracsTest}
 * (playground phase D6b, model v5 4.5): the framework half (the test-only
 * boot class in the framework package, the package registrar) runs in the
 * demo {@code cyrodracs_demo}. All tests of this repo live in
 * {@code photracs…} and use this context (since playground phase D10 there
 * is no test package {@code sciens.cyrodracs} and no test-only boot class
 * here any more; {@code photracs.guards.PackageBoundaryTest} keeps it so).
 */
@SpringBootTest
class PhotracsApplicationTests {

    /** The app's entity types (model package) and the Spring Data repositories (45 app + 3 framework). */
    static final int ENTITY_TYPES = 45;
    static final int REPOSITORIES = 48;

    @Autowired ApplicationContext context;

    @Test
    void contextLoadsWithTheFrameworkSwitchedOn() {
        FrameworkSwitchOnCheck.assertSwitchedOn(context, ENTITY_TYPES, REPOSITORIES);
    }

}
