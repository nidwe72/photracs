package photracs.guards;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;
import photracs.model.CameraLensMount;
import photracs.model.CameraLensMount2CameraProducerRepository;
import photracs.model.CameraLensMountRepository;
import photracs.model.CameraProducerRepository;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.ElementState;
import sciens.cyrodracs.appconfig.FilterNode;
import sciens.cyrodracs.appconfig.FilterNodeType;
import sciens.cyrodracs.appconfig.FilterOperator;
import sciens.cyrodracs.appconfig.ViewNode;
import sciens.cyrodracs.appconfig.service.DataFormEvaluationService;
import sciens.cyrodracs.appconfig.service.EntitySelectService;
import sciens.cyrodracs.appconfig.service.EnumValuesService;
import sciens.cyrodracs.appconfig.service.FilterExecutor;
import sciens.cyrodracs.appconfig.service.GridDataService;
import sciens.cyrodracs.appconfig.service.PendingDotPathResolverService;
import sciens.cyrodracs.appconfig.service.PendingDotPathResolverService.DirectFieldValue;
import sciens.cyrodracs.appconfig.service.PendingDotPathResolverService.DotPathColumn;
import sciens.cyrodracs.appconfig.service.ViewDataService;

import java.util.List;
import java.util.Map;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

/**
 * photracs' guard of the photo app's own data and configuration that the
 * framework tests checked while they ran on the camera model. The tests moved
 * to the demo {@code cyrodracs_demo} in playground phases D7d and D7e
 * (SearchableSelectTest, LockedSelectEvaluationTest, ListFilterAndSortTest,
 * ListViewExpressionFilterTest, ViewNodeAllowAddTest, DeleteGuardTest,
 * EnumValuesServiceTest, PendingDotPathResolverServiceTest); there they test
 * the framework on the demo's data. What only the photo app has stays checked
 * here, on the snapshot and its test-config: the producer labels of renderer
 * cameraProducerName (V0011), the 130 lens mounts, the camera counts, the
 * filtered producer views, the referrers of Pentax, Nikon and mapping 7, the
 * market segments of the seed (G.3) and the mount inventors. Runs in the
 * app's context.
 */
@SpringBootTest
class PhotoAppDataTest {

    @Autowired DataFormEvaluationService evaluation;
    @Autowired EntitySelectService selects;
    @Autowired ViewDataService viewData;
    @Autowired GridDataService gridData;
    @Autowired EnumValuesService enumValues;
    @Autowired PendingDotPathResolverService dotPaths;
    @Autowired AppConfigStore store;
    @Autowired CameraProducerRepository producers;
    @Autowired CameraLensMountRepository mounts;
    @Autowired CameraLensMount2CameraProducerRepository mappings;

    // ── from SearchableSelectTest (D7d) ────────────────────────────────────

    @Test
    @Transactional(readOnly = true)
    void theProducerLabelsAndTheCameraSearch() {
        Map<String, ElementState> states = evaluation.evaluate("e2eSearch", null, null, Map.of());
        assertEquals(503L, states.get("e2eAnyCamera").getTotalCount());
        ElementState producerSelect = states.get("e2eAnyProducer");
        // 13 + the camera-producer roles of Agfa and Voigtländer (mount producers, B2, V0045)
        assertEquals(15, producerSelect.getOptions().size());
        // renderer cameraProducerName on the company (V0011): years only when
        // the company has them, "Now" without a closing year
        List<String> labels = producerSelect.getOptions().stream().map(o -> o.getLabel()).toList();
        assertTrue(labels.contains("Ernemann (1889-1926)"), labels.toString());
        assertTrue(labels.contains("Mamiya (1940-Now)"), labels.toString());

        assertEquals(351, selects.candidatesFor("e2eSearch", "e2eAnyCamera", null, Map.of(), "NIKON", null)
                .getTotalCount());
        assertEquals(44, selects.candidatesFor("e2eSearch", "e2eAnyCamera", null, Map.of(), " nikon f ", null)
                .getTotalCount());
    }

    @Test
    @Transactional(readOnly = true) // the filter expression runs only in a read-only transaction (B4)
    void theCameraFormsMountsDependOnTheProducer() {
        // Pentax has the 2 mappings M42 and Pentax K (provider mountsForCamera)
        String pentax = producers.findByCompanySourceKey("maker:pentax").orElseThrow().getId().toString();
        assertEquals(2, selects.candidatesFor("camera", "cameraLensMount2CameraProducer", null,
                Map.of("producer", pentax), null, null).getTotalCount());
    }

    // ── from LockedSelectEvaluationTest (D7d) ──────────────────────────────

    @Test
    @Transactional(readOnly = true)
    void theMappingFormsLockedProducerAndThe130Mounts() {
        Set<String> locked = Set.of("cameraProducer");
        Map<String, ElementState> states = evaluation.evaluate("lensMountMappingForm", null, null,
                Map.of("cameraProducer", "4"), locked);
        assertEquals("Minolta", states.get("cameraProducer").getLabel());
        // the 130 mounts of the lens data (V0009, V0024, the 5 Fuji mounts of B2, V0045)
        assertTrue(states.get("cameraLensMount").isSearchable());
        assertEquals(130L, states.get("cameraLensMount").getTotalCount());
        // mapping 7 = M42 / Chinon
        assertEquals("Chinon", evaluation.evaluate("lensMountMappingForm", 7L, null, Map.of(), locked)
                .get("cameraProducer").getLabel());
    }

    // ── from ListFilterAndSortTest, ListViewExpressionFilterTest, ViewNodeAllowAddTest (D7e) ──

    @Test
    void theCameraListsAndViews() {
        FilterNode percent = comparison("name", FilterOperator.LIKE, FilterExecutor.containsPattern("%"));
        assertEquals(0, viewData.getDataPaged("e2eFieldsList", 0, 5, percent, null).totalCount(),
                "no camera name contains a literal %");
        // e2eExpressionProvider: its provider has only an expression filter, the list shows every mapping
        assertEquals(mappings.count(), viewData.getDataPaged("e2eExpressionProvider", 0, 5).totalCount());
        // the filtered producer views hide "+" (V0002), the camera list keeps it
        for (String code : new String[]{"Nikon", "Minolta", "chinonCameras"}) {
            assertFalse(view(code).isAllowAdd(), code);
        }
        assertTrue(view("cameras").isAllowAdd());
        assertNull(view("cameras").getAllowAddNodeId());
    }

    // ── from DeleteGuardTest (D7e) ─────────────────────────────────────────

    @Test
    void theReferrersOfPentaxNikonAndMapping7() {
        long mountsBefore = mounts.count(), mappingsBefore = mappings.count();
        IllegalStateException pentax = assertThrows(IllegalStateException.class,
                () -> viewData.delete("cameraProducers", 7L));
        assertEquals("Cannot delete CameraProducer 7: still referenced by "
                + "1 CameraLensMount (2) and 2 CameraLensMount2CameraProducer (2, 5).", pentax.getMessage());
        assertEquals(mountsBefore, mounts.count());
        assertEquals(mappingsBefore, mappings.count());
        // Nikon (3) has 351 cameras in the snapshot
        IllegalStateException nikon = assertThrows(IllegalStateException.class,
                () -> viewData.delete("cameraProducers", 3L));
        assertTrue(nikon.getMessage().matches(".*\\b351 Camera \\(\\d+(, \\d+){4}, …\\).*"), nikon.getMessage());
        // Mapping 7 (M42 / Chinon) is used by Chinon's 2 cameras
        IllegalStateException mapping = assertThrows(IllegalStateException.class,
                () -> gridData.deleteGridEntity("cameraProducer", "lensMountMappings", 7L));
        assertTrue(mapping.getMessage().startsWith(
                "Cannot delete CameraLensMount2CameraProducer 7: still referenced by 2 Camera ("), mapping.getMessage());
    }

    // ── from EnumValuesServiceTest (D7e) ───────────────────────────────────

    @Test
    @Transactional(readOnly = true)
    void theMarketSegmentsOfTheSeed() {
        // Seed G.3: Hasselblad PROFESSIONAL, Polaroid ENTRY_LEVEL, Leica PROSUMER +
        // PROFESSIONAL, Fuji and Nikon all four
        assertEquals(List.of("ENTRY_LEVEL", "ENTHUSIAST", "PROSUMER", "PROFESSIONAL"), segments(null));
        assertEquals(List.of("ENTRY_LEVEL"), segments("maker:polaroid"));
        assertEquals(List.of("PROFESSIONAL"), segments("maker:hasselblad"));
        assertEquals(List.of("PROSUMER", "PROFESSIONAL"), segments("maker:leitz"));
    }

    private List<String> segments(String producerSourceKey) {
        FilterNode filter = producerSourceKey == null ? null : comparison("producer.id", FilterOperator.EQUALS,
                String.valueOf(producers.findByCompanySourceKey(producerSourceKey).orElseThrow().getId()));
        return enumValues.getValues("cameras", null, null, "photoEquipmentMarketSegment", filter, null, null)
                .getValues();
    }

    // ── from PendingDotPathResolverServiceTest (D7e) ───────────────────────

    @Test
    @Transactional(readOnly = true)
    void theMountInventors() {
        CameraLensMount m42 = mounts.findBySourceKey("mount:m42").orElseThrow();
        CameraLensMount kMount = mounts.findBySourceKey("mount:pentax-k").orElseThrow();
        String row = "CAMERA_LENS_MOUNT_2_CAMERA_PRODUCER";
        assertEquals("M42", dotPaths.resolve(row,
                List.of(new DirectFieldValue(0, "cameraLensMount", m42.getId())),
                List.of(new DotPathColumn("cameraLensMount", "lensMountCaption"))).get(0).getDisplayValue());
        var inventors = dotPaths.resolve(row,
                List.of(new DirectFieldValue(0, "cameraLensMount", m42.getId()),
                        new DirectFieldValue(1, "cameraLensMount", kMount.getId())),
                List.of(new DotPathColumn("cameraLensMount.producer", "producerCaption")));
        Map<Integer, String> byRow = new java.util.HashMap<>();
        for (var r : inventors) byRow.put(r.getPendingRowIndex(), r.getDisplayValue());
        assertEquals("Zeiss Ikon", byRow.get(0), "M42's inventor");
        assertEquals("Pentax", byRow.get(1), "Pentax K's inventor");
    }

    // ── helpers ────────────────────────────────────────────────────────────

    private ViewNode view(String code) {
        return find(store.getAppConfig().getViewTree(), code);
    }

    private static ViewNode find(Map<String, ViewNode> nodes, String code) {
        for (ViewNode n : nodes.values()) {
            if (code.equals(n.getCode())) return n;
            ViewNode hit = find(childMap(n), code);
            if (hit != null) return hit;
        }
        return null;
    }

    private static Map<String, ViewNode> childMap(ViewNode n) {
        Map<String, ViewNode> map = new java.util.LinkedHashMap<>();
        for (ViewNode c : n.getChildren()) map.put(c.getCode(), c);
        return map;
    }

    private static FilterNode comparison(String field, FilterOperator operator, String value) {
        FilterNode n = new FilterNode();
        n.setType(FilterNodeType.COMPARISON);
        n.setField(field);
        n.setOperator(operator);
        n.setValue(value);
        return n;
    }
}
