package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import sciens.cyrodracs.appconfig.service.DataFormEvaluationService;

import java.util.Map;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

/**
 * A locked reference field is shown as text and loads no option list
 * (`filteredEntitySelect.md` F8). The mapping form as opened from a
 * producer's GRID: its producer field is bound to the parent and locked.
 */
@SpringBootTest
class LockedSelectEvaluationTest {

    private static final String FORM = "lensMountMappingForm";

    @Autowired DataFormEvaluationService evaluation;

    private Map<String, ElementState> evaluate(Long entityId, Map<String, String> formState) {
        return evaluation.evaluate(FORM, entityId, null, formState, Set.of("cameraProducer"));
    }

    @Test
    void theLockedProducerGetsItsTextAndNoOptions() {
        Map<String, ElementState> states = evaluate(null, Map.of("cameraProducer", "4"));
        ElementState producer = states.get("cameraProducer");
        assertNull(producer.getOptions(), "no option list for the locked producer");
        assertEquals("Minolta", producer.getLabel());
        assertFalse(producer.isMissing());
        // the open mount select is still evaluated: with the 130 mounts of
        // the lens data (V0009, V0024, the 5 Fuji mounts of B2, V0045) it is a searchable select (F9)
        assertTrue(states.get("cameraLensMount").isSearchable(), "the open mount select stays open");
        assertEquals(130L, states.get("cameraLensMount").getTotalCount());
        assertNull(states.get("cameraLensMount").getLabel());
    }

    @Test
    void aStoredRecordShowsItsStoredValue() {
        // mapping 7 = M42 / Chinon; nothing sent: the stored producer is shown
        ElementState producer = evaluate(7L, Map.of()).get("cameraProducer");
        assertNull(producer.getOptions());
        assertEquals("Chinon", producer.getLabel());
    }

    @Test
    void aMissingRecordIsMarkedNotAnError() {
        ElementState producer = evaluate(null, Map.of("cameraProducer", "999999")).get("cameraProducer");
        assertNull(producer.getOptions());
        assertNull(producer.getLabel());
        assertTrue(producer.isMissing());
    }

    @Test
    void noValueIsEmptyText() {
        ElementState producer = evaluate(null, Map.of()).get("cameraProducer");
        assertNull(producer.getOptions());
        assertNull(producer.getLabel());
        assertFalse(producer.isMissing());
    }

    @Test
    void withoutTheLockTheProducerGetsOptionsAsBefore() {
        ElementState producer = evaluation.evaluate(FORM, null, null, Map.of("cameraProducer", "4"))
                .get("cameraProducer");
        assertNotNull(producer.getOptions());
        assertNull(producer.getLabel());
    }
}
