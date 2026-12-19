package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.graphql.ExecutionGraphQlService;
import org.springframework.graphql.ExecutionGraphQlResponse;
import org.springframework.graphql.support.DefaultExecutionGraphQlRequest;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectRepository;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService;
import sciens.cyrodracs.appconfig.service.AppConfigMutationService;
import sciens.cyrodracs.appconfig.service.DataFormEvaluationService;
import sciens.cyrodracs.appconfig.service.EntitySelectService;
import sciens.cyrodracs.appconfig.web.AddNodeRequest;
import sciens.cyrodracs.appconfig.web.ChildValue;
import photracs.model.CameraProducerRepository;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * A reference field with many candidates is searched by typing
 * (`filteredEntitySelect.md` F9): the test form e2eSearch (test-config.sql)
 * has a select over all 503 cameras (e2eAnyCamera, renderer
 * e2eCameraCaption searching the name) and one over the 4 lens mounts
 * (e2eAnyProducer, 13 camera producers), which keeps its plain list.
 */
@SpringBootTest
class SearchableSelectTest {

    @Autowired DataFormEvaluationService evaluation;
    @Autowired EntitySelectService selects;
    @Autowired CameraProducerRepository producers;
    @Autowired ExecutionGraphQlService graphQl;
    @Autowired AppConfigStore store;
    @Autowired AppConfigChangeService changes;
    @Autowired AppConfigMutationService mutations;
    @Autowired AppConfigObjectRepository objects;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
        store.reload();
    }

    @Test
    @Transactional(readOnly = true)
    void aLongSelectIsSearchableAndASmallOneKeepsItsList() {
        Map<String, ElementState> states = evaluation.evaluate("e2eSearch", null, null, Map.of());

        ElementState cameras = states.get("e2eAnyCamera");
        assertTrue(cameras.isSearchable());
        assertEquals(503L, cameras.getTotalCount());
        assertNull(cameras.getOptions(), "a searchable field gets no options");

        ElementState producers = states.get("e2eAnyProducer");
        assertFalse(producers.isSearchable());
        // 13 + the camera-producer roles of Agfa and Voigtländer (mount producers, B2, V0045)
        assertEquals(15, producers.getOptions().size());
        assertNull(producers.getTotalCount());
        // renderer cameraProducerName on the company (V0011): years only
        // when the company has them, "Now" without a closing year
        List<String> labels = producers.getOptions().stream().map(o -> o.getLabel()).toList();
        assertTrue(labels.contains("testCP001"), labels.toString());
        assertTrue(labels.contains("Ernemann (1889-1926)"), labels.toString());
        assertTrue(labels.contains("Mamiya (1940-Now)"), labels.toString());
    }

    @Test
    void typingNarrowsAndTheCountSaysHowManyMatch() {
        var all = selects.candidatesFor("e2eSearch", "e2eAnyCamera", null, Map.of(), null, null);
        assertEquals(503, all.getTotalCount());
        assertEquals(EntitySelectService.SEARCH_THRESHOLD, all.getItems().size());

        var nikon = selects.candidatesFor("e2eSearch", "e2eAnyCamera", null, Map.of(), "NIKON", null);
        assertEquals(351, nikon.getTotalCount(), "contains, any case");
        assertEquals(EntitySelectService.SEARCH_THRESHOLD, nikon.getItems().size());

        var nikonF = selects.candidatesFor("e2eSearch", "e2eAnyCamera", null, Map.of(), " nikon f ", null);
        assertEquals(44, nikonF.getTotalCount(), "the term is trimmed");
        assertEquals(44, nikonF.getItems().size());
        assertTrue(nikonF.getItems().stream().allMatch(o -> o.getLabel().toLowerCase().contains("nikon f")));

        var none = selects.candidatesFor("e2eSearch", "e2eAnyCamera", null, Map.of(), "50%_", null);
        assertEquals(0, none.getTotalCount(), "% and _ are matched literally");
    }

    @Test
    void theSizeIsCappedAtTheThreshold() {
        assertEquals(5, selects.candidatesFor("e2eSearch", "e2eAnyCamera", null, Map.of(), null, 5)
                .getItems().size());
        assertEquals(EntitySelectService.SEARCH_THRESHOLD,
                selects.candidatesFor("e2eSearch", "e2eAnyCamera", null, Map.of(), null, 1000).getItems().size());
    }

    @Test
    @Transactional(readOnly = true) // the filter expression runs only in a read-only transaction (B4)
    void theUnsavedFormValuesFilterTheCandidates() {
        // The camera form's mount select (provider mountsForCamera) depends on
        // the producer chosen in the form (reloadOnChangeOf, F3)
        // Pentax has the 2 mappings M42 and Pentax K
        String pentax = producers.findByCompanySourceKey("maker:pentax").orElseThrow().getId().toString();
        var forPentax = selects.candidatesFor("camera", "cameraLensMount2CameraProducer", null,
                Map.of("producer", pentax), null, null);
        assertEquals(2, forPentax.getTotalCount());
        assertEquals(2, forPentax.getItems().size());
    }

    @Test
    void theQueryIsReachableOverGraphQl() {
        var request = new DefaultExecutionGraphQlRequest("""
                { entitySelectCandidates(input: {dataFormCode: "e2eSearch", elementCode: "e2eAnyCamera",
                    term: "nikon f", size: 3}) { totalCount items { id label } } }""",
                null, null, null, "ss1", Locale.ROOT);
        ExecutionGraphQlResponse response = graphQl.execute(request).block();
        assertTrue(response.getErrors().isEmpty(), response.getErrors().toString());
        Map<String, Object> result = response.field("entitySelectCandidates").getValue();
        assertEquals(44, ((Number) result.get("totalCount")).intValue());
        assertEquals(3, ((List<?>) result.get("items")).size());
    }

    @Test
    void aLongSelectWhoseRendererCannotSearchIsHinted() {
        assertTrue(store.getIssues().stream().noneMatch(i -> i.code().equals("SEARCH_WITHOUT_SEARCH_FIELDS")),
                store.getIssues().toString());

        long root = store.getAppConfig().getId();
        changes.apply(() -> mutations.addNode(new AddNodeRequest(root, "EntityRenderer", "ssBareCamera", null)));
        long renderer = tx.execute(s -> objects.findAll().stream()
                .filter(o -> "ssBareCamera".equals(o.getCode())).findFirst().orElseThrow().getId());
        undo.add(() -> changes.apply(() -> mutations.deleteNode(renderer)));
        changes.apply(() -> mutations.setChildValues(renderer, null, List.of(
                new ChildValue("EntityRendererEntityType", null, "CAMERA"),
                new ChildValue("EntityRendererTemplate", "{{name}}", null))));
        changes.apply(() -> mutations.setChildValues(100360L, null,
                List.of(new ChildValue("EntityRendererRef", "ssBareCamera", null))));
        undo.add(() -> changes.apply(() -> mutations.setChildValues(100360L, null,
                List.of(new ChildValue("EntityRendererRef", "e2eCameraCaption", null)))));

        assertTrue(store.getIssues().stream().anyMatch(i -> i.code().equals("SEARCH_WITHOUT_SEARCH_FIELDS")
                && i.message().contains("ssBareCamera")), store.getIssues().toString());
    }
}
