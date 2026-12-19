package sciens.cyrodracs.appconfig.service;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import sciens.cyrodracs.appconfig.AppConfig;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.DataForm;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.appconfig.EntityTypeRegistry;
import photracs.model.CameraLensMount2CameraProducer;

import static org.junit.jupiter.api.Assertions.*;

/** One place decides a GRID's rows (`gridElement.md` G9.6; framework phase G9a). */
@SpringBootTest
class GridSurfaceResolverTest {

    @Autowired GridSurfaceResolver resolver;
    @Autowired AppConfigStore store;
    @Autowired EntityTypeRegistry entityTypes;

    @Test
    void theProducersMountTableShowsMappingsThroughItsProvider() {
        GridSurfaceResolver.GridSurface s = resolver.resolve("cameraProducer", "lensMountMappings");
        assertEquals(CameraLensMount2CameraProducer.class, s.entityClass());
        assertEquals("mountsForCurrentProducer", s.provider().getCode());
        assertEquals("lensMountMappings", s.element().getCode());
        assertEquals("cameraProducer", s.form().getCode());
        assertFalse(s.noRows());
    }

    @Test
    void wrongCodesAreRefusedWithTheirName() {
        assertEquals("DataForm not found: nope",
                assertThrows(IllegalArgumentException.class, () -> resolver.resolve("nope", "x")).getMessage());
        assertEquals("GRID element not found: name",
                assertThrows(IllegalArgumentException.class, () -> resolver.resolve("cameraProducer", "name")).getMessage());
        assertEquals("GRID element not found: nope",
                assertThrows(IllegalArgumentException.class, () -> resolver.resolve("cameraProducer", "nope")).getMessage());
    }

    @Test
    void theConfigCheckVariantGivesNullInsteadOfFailing() {
        AppConfig config = store.getAppConfig();
        DataForm form = config.getDataForms().get("cameraProducer");
        DataFormElement grid = form.getElements().get("lensMountMappings");
        assertNotNull(GridSurfaceResolver.resolveOrNull(config, form, grid, entityTypes));

        DataFormElement noProvider = new DataFormElement();
        noProvider.setCode("withoutProvider");
        assertNull(GridSurfaceResolver.resolveOrNull(config, form, noProvider, entityTypes));
    }
}
