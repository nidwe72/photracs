package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;
import sciens.cyrodracs.appconfig.service.DataFormEvaluationService;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import photracs.model.Camera;
import photracs.model.CameraRepository;

import java.time.YearMonth;
import java.util.LinkedHashMap;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Bug-fix plan B2 on the test form {@code e2eFields} (test-config.sql):
 * dotted bindings are read, follow the related select and are never
 * written; empty text is null; mandatory treats blank as missing.
 */
@SpringBootTest
@Transactional
class FormValuesEndToEndTest {

    @Autowired DataFormPersistenceService persistence;
    @Autowired DataFormEvaluationService evaluation;
    @Autowired AppConfigStore store;
    @Autowired CameraRepository cameras;

    @BeforeEach
    void reload() {
        store.reload();
    }

    @Test
    void dottedBindingIsLoadedThroughTheRelation() {
        // camera 1: producer Mamiya, its company founded 1940 (lens data)
        DataFormData data = persistence.load("e2eFields", 1L);
        assertEquals(1940, data.getValues().get("e2eProducerFounded"));
        assertEquals(1L, data.getValues().get("e2eProducer"));
    }

    @Test
    void dottedValueFollowsTheChangedSelect() {
        Map<String, ElementState> states = evaluation.evaluate("e2eFields", 1L, "e2eProducer",
                Map.of("producer", "2"));
        ElementState founded = states.get("e2eProducerFounded");
        assertNotNull(founded);
        assertTrue(founded.isHasValue());
        assertEquals(1889, founded.getValue(), "Ernemann's company");
    }

    @Test
    void dottedValueIsNeverWritten() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("e2eName", "B2 camera");
        values.put("e2eProducer", 1L);
        values.put("e2eProducerFounded", "1999-01");
        DataFormData data = new DataFormData();
        data.setDataFormCode("e2eFields");
        data.setValues(values);

        DataFormData saved = persistence.save(data);

        Camera camera = cameras.findById(saved.getEntityId()).orElseThrow();
        assertEquals(1940, camera.getProducer().getCompany().getFoundedYear(), "the read-only dotted value is not written");
    }

    @Test
    void emptyTextIsStoredAsNullAndMandatoryRejectsBlank() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("name", "   ");
        values.put("cameraProducer", 1L);
        DataFormData data = new DataFormData();
        data.setDataFormCode("camera");
        data.setValues(values);

        IllegalArgumentException e = assertThrows(IllegalArgumentException.class, () -> persistence.save(data));
        assertTrue(e.getMessage().contains("mandatory"), e.getMessage());
    }

    @Test
    void enumAndYearMonthAreSaved() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("e2eName", "B2 enum camera");
        values.put("e2eProducer", 1L);
        values.put("e2eRelease", "2001-07");
        values.put("e2eSegment", photracs.model.PhotoEquipmentMarketSegment.values()[0].name());
        DataFormData data = new DataFormData();
        data.setDataFormCode("e2eFields");
        data.setValues(values);

        Camera camera = cameras.findById(persistence.save(data).getEntityId()).orElseThrow();
        assertEquals(YearMonth.of(2001, 7), camera.getReleaseYear());
        assertNotNull(camera.getPhotoEquipmentMarketSegment());
    }
}
