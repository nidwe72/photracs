package sciens.enablecheck;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.SpringBootConfiguration;
import org.springframework.boot.autoconfigure.EnableAutoConfiguration;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ApplicationContext;
import sciens.cyrodracs.EnableCyrodracs;
import sciens.cyrodracs.EnableCyrodracsTest;

/**
 * The framework switched on by {@link EnableCyrodracs} alone (separation phase
 * S4b1, R5-QA): the boot class lies outside the framework package and has no
 * component scan of its own, as an application's will. The annotation must
 * bring the framework's beans, its packages and the model package from the
 * setting (JPA entities, repositories, registry) and the framework's own
 * {@code DataSource} and {@code GraphQlSource}. A second Spring context in the
 * test run.
 */
@SpringBootTest(classes = EnableCyrodracsAloneTest.AloneApp.class)
class EnableCyrodracsAloneTest {

    @SpringBootConfiguration
    @EnableAutoConfiguration
    @EnableCyrodracs
    static class AloneApp {
    }

    @Autowired ApplicationContext context;

    @Test
    void annotationAloneSwitchesTheFrameworkOn() {
        EnableCyrodracsTest.assertFrameworkSwitchedOn(context);
    }
}
