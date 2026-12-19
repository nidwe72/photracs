package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import sciens.cyrodracs.appconfig.service.ViewDataService;

import static org.junit.jupiter.api.Assertions.assertEquals;

/**
 * The views Nikon, Minolta and Chinon Cameras filter on the producer's id
 * since migration V0010 (lens phase L3a), not on its name, and show the
 * same cameras as before (counts of the snapshot).
 */
@SpringBootTest
class ProducerViewsTest {

    @Autowired ViewDataService viewData;

    @Test
    void theProducerViewsShowTheirCameras() {
        assertEquals(351, viewData.getDataPaged("Nikon", 0, 5).totalCount());
        assertEquals(1, viewData.getDataPaged("Minolta", 0, 5).totalCount());
        assertEquals(2, viewData.getDataPaged("chinonCameras", 0, 5).totalCount());
    }
}
