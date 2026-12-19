package photracs;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ApplicationContext;
import sciens.cyrodracs.EnableCyrodracsTest;

/**
 * The application's own context ({@link PhotracsApplication}, separation phase
 * S4b2): it starts, and the framework is switched on once (the same checks as
 * {@code EnableCyrodracsTest}). The tests in {@code photracs.model} use this
 * context too; the framework tests in {@code sciens.cyrodracs} use the
 * test-only boot class {@code sciens.cyrodracs.CyrodracsTestApplication}.
 */
@SpringBootTest
class PhotracsApplicationTests {

    @Autowired ApplicationContext context;

    @Test
    void contextLoadsWithTheFrameworkSwitchedOn() {
        EnableCyrodracsTest.assertFrameworkSwitchedOn(context);
    }

}
