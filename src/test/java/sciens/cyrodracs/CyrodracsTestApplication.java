package sciens.cyrodracs;

import org.springframework.boot.SpringBootConfiguration;
import org.springframework.boot.autoconfigure.EnableAutoConfiguration;

/**
 * Test-only boot class of the framework tests (separation phase S4b2): the
 * tests below {@code sciens.cyrodracs} find it as their
 * {@code @SpringBootConfiguration}, since the application's boot class
 * ({@code photracs.PhotracsApplication}) lies in another package. Like an
 * application's, it switches the framework on with {@link EnableCyrodracs};
 * the model package comes from the setting {@code cyrodracs.app.model-package}.
 * No component scan of its own: {@code CyrodracsConfiguration} scans the
 * framework and leaves this class out.
 */
@SpringBootConfiguration
@EnableAutoConfiguration
@EnableCyrodracs
public class CyrodracsTestApplication {
}
