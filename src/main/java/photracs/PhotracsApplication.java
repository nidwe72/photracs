package photracs;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import sciens.cyrodracs.EnableCyrodracs;

/**
 * The photracs application (cameras and lenses) on the cyrodracs framework.
 * {@code @SpringBootApplication} scans and registers this package, which holds
 * the model package {@code photracs.model} (setting
 * {@code cyrodracs.app.model-package}); {@link EnableCyrodracs} switches the
 * framework on (separation phase S4b2).
 */
@SpringBootApplication
@EnableCyrodracs
public class PhotracsApplication {

    public static void main(String[] args) {
        SpringApplication.run(PhotracsApplication.class, args);
    }

}
