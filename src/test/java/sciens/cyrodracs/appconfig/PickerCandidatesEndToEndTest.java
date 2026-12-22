package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;
import sciens.cyrodracs.appconfig.service.PickerCandidatesService;
import photracs.model.CameraLensMount;
import photracs.model.CameraLensMountRepository;
import photracs.model.CameraProducer;
import photracs.model.CameraProducerRepository;

import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

import static org.junit.jupiter.api.Assertions.*;

/**
 * End-to-end tests for the column-filter picker endpoint
 * ({@link PickerCandidatesService#getCandidates}).
 *
 * <p>Phase 2 scope: protocol + validation. The CF3.4.3 algorithm itself lands
 * in Phase 3; baseline tests here verify the existing CF3.4.1-only behaviour
 * still holds with the new request shape, and that malformed requests are
 * rejected loudly per the spec's <em>Edge cases</em> section.
 *
 * <p>Prerequisites (seeded by sibling tests in the same suite):
 * <ul>
 *   <li>{@code FujiLensMountInsertTest} — producers + mounts + mappings</li>
 *   <li>photo app configuration in the snapshot — lensMountMappings GRID with the
 *       Inventor column (key {@code cameraLensMount.producer}) and
 *       producerCaption.searchFields</li>
 * </ul>
 */
@SpringBootTest
class PickerCandidatesEndToEndTest {

    @Autowired PickerCandidatesService pickerService;
    @Autowired AppConfigStore appConfigStore;
    @Autowired CameraProducerRepository producerRepo;
    @Autowired CameraLensMountRepository mountRepo;

    @BeforeEach
    void reloadConfig() {
        appConfigStore.reload();
    }

    /** I11 — pickerColumnKey doesn't exist on the surface → IllegalArgumentException. */
    @Test
    @Transactional(readOnly = true)
    void rejectsUnknownColumnKey() {
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();

        IllegalArgumentException ex = assertThrows(IllegalArgumentException.class, () ->
                pickerService.getCandidates(
                        null, "cameraProducer", "lensMountMappings",
                        "doesNotExist", null,
                        0, 20,
                        null, pentax.getId()));

        assertTrue(ex.getMessage().contains("doesNotExist"),
                "Error should name the offending column: " + ex.getMessage());
    }

    /**
     * I12 — pickerColumnKey resolves to a non-ENTITY_REF column → reject loudly.
     * Per CF3.4.3 <em>Edge cases</em>: pickers exist only for ENTITY_REF columns
     * (CF1.2). The frontend reads the column's filterType from
     * columnFilterMetadata and MUST NOT issue a picker request for any other
     * type. A failure here signals a client-side defect — fail visibly, do not
     * silently degrade.
     *
     * <p>The {@code lensMountMappings} GRID has no STRING column, so the test
     * targets a hypothetical malformed key that would resolve via JPA metamodel
     * to a non-association attribute. We use {@code id}, which is a plain
     * {@code Long} on every entity — not a MANY_TO_ONE / ONE_TO_ONE.
     */
    @Test
    @Transactional(readOnly = true)
    void rejectsNonEntityRefColumnKey() {
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();

        IllegalArgumentException ex = assertThrows(IllegalArgumentException.class, () ->
                pickerService.getCandidates(
                        null, "cameraProducer", "lensMountMappings",
                        "id", null,
                        0, 20,
                        null, pentax.getId()));

        assertTrue(ex.getMessage().toLowerCase().contains("entity reference")
                        || ex.getMessage().toLowerCase().contains("not found"),
                "Error should explain non-ENTITY_REF rejection or column-lookup failure: "
                        + ex.getMessage());
    }

    /**
     * I1 — Canonical CF3.4.3 worked example. Editing Pentax, no other filters,
     * Inventor picker returns the 2 distinct inventors visible in the GRID:
     * ZeissIkon (invented M42) and Pentax (invented Pentax K).
     */
    @Test
    @Transactional(readOnly = true)
    void inventorPickerOnPentaxReturnsZeissIkonAndPentax() {
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();

        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount.producer", null,
                0, 20,
                null, pentax.getId());

        assertEquals(2, result.getTotalCount(),
                "CF3.4.3 should restrict the Inventor picker to {ZeissIkon, Pentax}");
        Set<String> labels = result.getItems().stream()
                .map(PickerCandidate::getLabel)
                .collect(Collectors.toSet());
        assertEquals(Set.of("Zeiss Ikon", "Pentax"), labels);
    }

    /**
     * I9 — TDD anchor. Inventor picker with cameraLensMount=M42 set on a
     * different column. The inner DISTINCT runs with both clauses
     * (cameraProducer.id=Pentax.id AND cameraLensMount.id=M42.id), narrowing
     * to the single row whose inventor is ZeissIkon (M42's creator).
     */
    @Test
    @Transactional(readOnly = true)
    void inventorPickerWithCameraLensMountM42_narrowsToZeissIkonOnly() {
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();
        CameraLensMount m42 = mountRepo.findAll().stream()
                .filter(m -> "M42".equals(m.getName()))
                .findFirst().orElseThrow();

        // user has set cameraLensMount = M42 — wire shape is cameraLensMount.id
        // because the column is an ENTITY_REF (the frontend compares by id).
        FilterNode otherFilter = new FilterNode();
        otherFilter.setType(FilterNodeType.COMPARISON);
        otherFilter.setField("cameraLensMount.id");
        otherFilter.setOperator(FilterOperator.EQUALS);
        otherFilter.setValue(m42.getId().toString());
        FilterNode userFilter = new FilterNode();
        userFilter.setType(FilterNodeType.AND_GROUP);
        userFilter.setChildren(List.of(otherFilter));

        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount.producer", null,
                0, 20,
                userFilter, pentax.getId());

        assertEquals(1, result.getTotalCount(),
                "CF3.4.3 inner DISTINCT should respect otherUserFilters: M42's only inventor is ZeissIkon");
        assertEquals("Zeiss Ikon", result.getItems().get(0).getLabel());
    }

    /**
     * I2 — Same picker, user has already selected ZeissIkon. Excel-autofilter
     * convention: own filter is excluded from the inner DISTINCT, so the user
     * can switch to Pentax.
     */
    @Test
    @Transactional(readOnly = true)
    void inventorPickerWithOwnFilterSet_stillReturnsBothCandidates() {
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();
        CameraProducer zeissIkon = producerRepo.findByCompanySourceKey("maker:zeiss-ikon").orElseThrow();

        // picker's own column is "cameraLensMount.producer"; an ENTITY_REF, so the
        // wire-level field is "cameraLensMount.producer.id". The strip helper's
        // prefix rule treats this as the picker's own filter and drops it.
        FilterNode ownFilter = new FilterNode();
        ownFilter.setType(FilterNodeType.COMPARISON);
        ownFilter.setField("cameraLensMount.producer.id");
        ownFilter.setOperator(FilterOperator.EQUALS);
        ownFilter.setValue(zeissIkon.getId().toString());
        FilterNode userFilter = new FilterNode();
        userFilter.setType(FilterNodeType.AND_GROUP);
        userFilter.setChildren(List.of(ownFilter));

        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount.producer", null,
                0, 20,
                userFilter, pentax.getId());

        assertEquals(2, result.getTotalCount(),
                "Picker's own filter MUST be stripped — user must be able to switch values");
    }

    /**
     * I3 — cameraLensMount picker on Pentax's GRID. Only the 2 mounts of
     * Pentax's mappings (M42, Pentax K) appear; e.g. Nikon F is excluded.
     */
    @Test
    @Transactional(readOnly = true)
    void cameraLensMountPickerOnPentaxReturnsM42AndPentaxK() {
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();

        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount", null,
                0, 20,
                null, pentax.getId());

        assertEquals(2, result.getTotalCount(),
                "CF3.4.3 should restrict cameraLensMount picker to mounts Pentax has adopted");
        Set<String> labels = result.getItems().stream()
                .map(PickerCandidate::getLabel)
                .collect(Collectors.toSet());
        assertEquals(Set.of("M42", "Pentax K"), labels);
        assertFalse(labels.contains("Nikon F"));
    }

    /**
     * I7 — Typeahead matches via name. With the canonical {ZeissIkon, Pentax}
     * candidate set, typing "Pent" narrows to one match.
     */
    @Test
    @Transactional(readOnly = true)
    void typeaheadByName_narrowsToPentax() {
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();

        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount.producer", "Pent",
                0, 20,
                null, pentax.getId());

        assertEquals(1, result.getTotalCount());
        assertEquals("Pentax", result.getItems().get(0).getLabel());
    }

    /**
     * Brand-new (transient) producer — Inventor picker must show zero
     * candidates because no CameraLensMount2CameraProducer rows can
     * possibly reference a producer that doesn't yet exist. Mirrors the
     * GRID's own zero-rows behaviour in create-new mode (see
     * {@code GridDataEndToEndTest#gridReturnsZeroRowsInCreateNewMode}, in
     * the demo app since playground phase D7c).
     *
     * <p>Driven by the GRID's {@code parentReference}: with no record id
     * the row predicate is the never-true {@code id IS NULL}
     * (gridElement.md G9.7); CF3.4.3's inner DISTINCT then yields no candidate ids and
     * the outer SELECT's IN-clause matches nothing.
     */
    @Test
    @Transactional(readOnly = true)
    void inventorPickerInCreateNewMode_returnsZeroCandidates() {
        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount.producer", null,
                0, 20,
                null, null);   // no editor entity, no user filter

        assertEquals(0, result.getTotalCount(),
                "Create-new mode: no mappings exist yet, so picker MUST be empty");
        assertTrue(result.getItems().isEmpty());
    }

    /**
     * I8 — Typeahead matches via a non-displayed searchField. The
     * producerCaption template renders only the company name, but its
     * searchFields include company.foundedYear. Typing "1919" matches
     * Pentax via that year even though the displayed label doesn't show it — the
     * search/display decoupling promise of CF3.5.1.
     */
    @Test
    @Transactional(readOnly = true)
    void typeaheadByFoundationYear_matchesPentaxViaNonDisplayedField() {
        CameraProducer pentax = producerRepo.findByCompanySourceKey("maker:pentax").orElseThrow();

        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount.producer", "1919",
                0, 20,
                null, pentax.getId());

        // Pentax was founded 1919, Zeiss Ikon 1926 (lens data): only
        // Pentax matches "1919".
        assertEquals(1, result.getTotalCount(),
                "searchFields[company.foundedYear] should match Pentax even though the template only shows name");
        assertEquals("Pentax", result.getItems().get(0).getLabel());
    }

    // ─── CF3.4.4 — Pending Rows in the Picker Candidate Set ────────────────

    /**
     * CF3.4.4 — direct column key, create-new mode with pending IDs. The
     * pending CameraLensMount IDs become the picker candidate set directly
     * (no remainder to walk). Mirrors the canonical example in CF3.4.4
     * <em>Example A — Lens Mount column</em>.
     */
    @Test
    @Transactional(readOnly = true)
    void directColumn_pendingIdsBecomeCandidates_inCreateNewMode() {
        CameraLensMount m42 = mountRepo.findBySourceKey("mount:m42").orElseThrow();
        CameraLensMount kMount = mountRepo.findBySourceKey("mount:pentax-k").orElseThrow();

        Map<String, List<Long>> pending = Map.of(
                "cameraLensMount", List.of(m42.getId(), kMount.getId()));

        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount", null,
                0, 20,
                null, null,                  // create-new: no editor entity
                pending);

        Set<String> labels = result.getItems().stream()
                .map(PickerCandidate::getLabel)
                .collect(Collectors.toSet());
        assertEquals(2, result.getTotalCount(),
                "Direct-column augmentation: 2 pending IDs → 2 candidates");
        assertTrue(labels.contains("M42") && labels.contains("Pentax K"),
                "Picker should surface M42 and Pentax K from pending IDs: " + labels);
    }

    /**
     * CF3.4.4 — dot-path column key, create-new mode with pending IDs. The
     * backend walks the remainder (`producer`) over the first-segment target
     * type (`CameraLensMount`) to yield the inventor producers. Mirrors the
     * canonical example in CF3.4.4 <em>Example B — Inventor column</em>.
     */
    @Test
    @Transactional(readOnly = true)
    void dotPathColumn_pendingIdsResolveViaRemainder_inCreateNewMode() {
        CameraLensMount m42 = mountRepo.findBySourceKey("mount:m42").orElseThrow();
        CameraLensMount kMount = mountRepo.findBySourceKey("mount:pentax-k").orElseThrow();

        Map<String, List<Long>> pending = Map.of(
                "cameraLensMount", List.of(m42.getId(), kMount.getId()));

        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount.producer", null,
                0, 20,
                null, null,                  // create-new: no editor entity
                pending);

        Set<String> labels = result.getItems().stream()
                .map(PickerCandidate::getLabel)
                .collect(Collectors.toSet());
        // M42 was invented by ZeissIkon; Pentax K was invented by Pentax.
        assertEquals(2, result.getTotalCount(),
                "Dot-path augmentation: backend walks .producer to yield 2 inventors");
        assertTrue(labels.contains("Zeiss Ikon") && labels.contains("Pentax"),
                "Picker should surface ZeissIkon and Pentax as inventors: " + labels);
    }

    /**
     * CF3.4.4 — empty {@code pendingRowDirectValues} reduces to CF3.4.3
     * behaviour (zero candidates in create-new mode). This is the
     * non-regression check.
     */
    @Test
    @Transactional(readOnly = true)
    void emptyPendingValues_reducesToCF343_inCreateNewMode() {
        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount", null,
                0, 20,
                null, null,
                Map.of());                   // empty map — no augmentation

        assertEquals(0, result.getTotalCount(),
                "Empty pendingRowDirectValues: picker reduces to CF3.4.3, zero candidates");
    }

    /**
     * CF3.4.4 — pendingRowDirectValues entry whose fieldName doesn't match
     * the picker column's first segment is ignored. Augmentation contributes
     * nothing; picker reduces to CF3.4.3.
     */
    @Test
    @Transactional(readOnly = true)
    void unrelatedPendingFieldName_ignored_inCreateNewMode() {
        // 'cameraProducer' is a direct field on the row entity, but it is
        // also the picker column's own first segment in this test, so we
        // use a definitely-unrelated key — 'fooBar' — to verify the picker
        // truly ignores fields it didn't ask about.
        Map<String, List<Long>> pending = Map.of(
                "fooBar", List.of(1L, 2L));

        var result = pickerService.getCandidates(
                null, "cameraProducer", "lensMountMappings",
                "cameraLensMount", null,
                0, 20,
                null, null,
                pending);

        assertEquals(0, result.getTotalCount(),
                "Unrelated fieldName: backend ignores it and picker reduces to CF3.4.3");
    }
}
