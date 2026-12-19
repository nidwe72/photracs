package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.DataForm;
import sciens.cyrodracs.appconfig.DataFormData;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.appconfig.DataFormElementType;
import sciens.cyrodracs.appconfig.ElementState;
import sciens.cyrodracs.appconfig.ValidityResult;
import sciens.cyrodracs.appconfig.service.DataFormEvaluationService;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.expression.ExpressionContext;
import sciens.cyrodracs.expression.ExpressionResolver;
import sciens.cyrodracs.expression.ValidityOutcome;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Focal kind, focal and apertures on the lens form (lens model update
 * A3b-2, V0033; lenses.md L18.19): the V0019 block moved from the lens
 * model form, the rules rewritten for {@link CameraLens}; before in
 * {@code LensModelFormTest} on the model. Real rows of the snapshot: lens
 * 233 of model 202 "Sony Carl Zeiss Vario-Sonnar T* 24–70 mm f/2,8 ZA SSM"
 * (VARIOFOCAL 24–70, f/2.8–2.8, Sony), lens 89 of model 80 "7Artisans 25 mm
 * f/0,95" (UNIFOCAL 25, f/0.95). Saved records are put back or deleted.
 */
@SpringBootTest
class LensFocalFormTest {

    private static final long ZOOM = 233L;
    private static final long PRIME = 89L;
    private static final String DECIMALS = "At least 0.5, at most 2 decimals.";

    @Autowired AppConfigStore store;
    @Autowired ExpressionResolver expressions;
    @Autowired DataFormPersistenceService persistence;
    @Autowired DataFormSaveService saveService;
    @Autowired DataFormEvaluationService evaluation;
    @Autowired CameraLensRepository lenses;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private DataForm form() {
        return store.getAppConfig().getDataForms().get("lensForm");
    }

    // ── order and configuration ───────────────────────────────────────

    @Test
    void theFocalBlockFollowsTheOtherPartsOfTheLensKey() {
        assertEquals(List.of("model", "company", "version", "mount", "generation", "focalKind", "focalFrom", "focalTo",
                "apertureFrom", "apertureTo", "applicationArea", "fromEarliest", "fromLatest", "fromCirca", "toEarliest", "toLatest", "toOngoing", "datingCertainty", "datingReason",
                "mountCertainty", // the lens dating of B1 (V0043)
                "apertureMechanism", "focusDrive", "stabilised", "oftenSoldAsKit", // the lens facts of B3 (V0052)
                "shutterOptions", // the option table of A4b (V0037)
                "notes"), // the lens notes of B3 (V0052)
                List.copyOf(form().getElements().keySet()));
    }

    @Test
    void theFocalKindIsAMandatoryRadioAndTheAperturesBindTheLensFields() {
        Map<String, DataFormElement> e = form().getElements();
        assertEquals(DataFormElementType.RADIO_GROUP, e.get("focalKind").getType());
        assertTrue(e.get("focalKind").isMandatory());
        assertEquals(List.of("UNIFOCAL", "VARIOFOCAL", "RANGE", "UNKNOWN"), e.get("focalKind").getOptions());
        assertTrue(e.get("focalTo").isMandatory());
        assertFalse(e.get("apertureTo").isMandatory());
        assertEquals("focalMin", e.get("focalFrom").bindingPath());
        assertEquals("focalMax", e.get("focalTo").bindingPath());
        assertEquals("largestApertureWide", e.get("apertureFrom").bindingPath());
        assertEquals("largestApertureTele", e.get("apertureTo").bindingPath());
        assertFalse(e.get("company").isEditable(), "the read-only element of the chain (N5)");
        assertEquals("version.model.producer.company.name", e.get("company").bindingPath(),
                "through the version since A3c-2 (V0035)");
        assertEquals(List.of("version", "focalKind"), List.copyOf(e.get("company").getReloadOnChangeOf()));
        assertEquals(List.of("company"), List.copyOf(e.get("focalTo").getReloadOnChangeOf()));
        assertEquals(List.of("company"), List.copyOf(e.get("apertureTo").getReloadOnChangeOf()));
        assertEquals("lensHasFocalRange", e.get("focalTo").getVisibilityRule().getExpressionRef());
        assertEquals("lensFocalToValid", e.get("focalTo").getValidityRule().getExpressionRef());
        assertTrue(store.getIssues().stream().noneMatch(i -> i.toString().contains("lensForm")
                        || i.toString().contains("lensHasFocalRange")), store.getIssues().toString());
    }

    // ── the chain over "company" (R4-2 fix b, R5-6) ───────────────────

    @Test
    void changingTheFocalKindReachesTheToFieldsThroughCompany() {
        Map<String, ElementState> opened = evaluation.evaluate("lensForm", ZOOM, null, Map.of());
        assertTrue(opened.get("focalTo").isVisible());
        assertEquals("Sony", opened.get("company").getValue());

        Map<String, ElementState> prime = evaluation.evaluate("lensForm", ZOOM, "focalKind",
                Map.of("focalKind", "UNIFOCAL", "focalMin", "24", "focalMax", "70"));
        assertEquals(Set.of("company", "focalTo", "apertureTo"), prime.keySet());
        assertFalse(prime.get("focalTo").isVisible());
        assertFalse(prime.get("apertureTo").isVisible());

        Map<String, ElementState> range = evaluation.evaluate("lensForm", ZOOM, "focalKind",
                Map.of("focalKind", "RANGE", "focalMin", "24", "focalMax", "70"));
        assertTrue(range.get("focalTo").isVisible());
        assertTrue(range.get("apertureTo").isVisible());
    }

    @Test
    void theCompanyOfANewLensStaysShownWhenTheFocalKindChanges() {
        long version = lenses.findById(ZOOM).orElseThrow().getVersion().getId();
        Map<String, ElementState> s = evaluation.evaluate("lensForm", null, "focalKind",
                Map.of("version", String.valueOf(version), "focalKind", "UNIFOCAL"));
        assertEquals("Sony", s.get("company").getValue());
    }

    // ── messages (N10) ────────────────────────────────────────────────

    private Map<String, String> check(Long id, Object... kv) {
        Map<String, Object> values = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) values.put((String) kv[i], kv[i + 1]);
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        d.setEntityId(id);
        d.setValues(values);
        Map<String, String> out = new LinkedHashMap<>();
        for (ValidityResult r : persistence.check(d)) out.put(r.getElement(), r.getMessage());
        return out;
    }

    @Test
    void theNumberRulesGiveTheirMessages() {
        assertEquals(Map.of(), check(ZOOM));
        assertEquals(Map.of("focalTo", "Must not be before focalFrom."), check(ZOOM, "focalTo", 20));
        assertEquals(Map.of("apertureFrom", DECIMALS), check(PRIME, "apertureFrom", 0.955));
        assertEquals(Map.of("focalFrom", DECIMALS), check(PRIME, "focalFrom", 0.4));
        assertEquals(Map.of(), check(PRIME, "focalFrom", 0.62), "a converter factor with 2 decimals");
        assertEquals(Map.of("apertureTo", "Fill in 'to' as well."), check(ZOOM, "apertureTo", null));
        assertEquals(Map.of(), check(ZOOM, "apertureFrom", null, "apertureTo", null), "no aperture at all");
        // A prime has no "to": its hidden rules do not apply
        assertEquals(Map.of(), check(PRIME, "apertureTo", null, "focalTo", 3));
    }

    // ── saving a zoom and a prime ─────────────────────────────────────

    /** A new lens of model 80 on the Barrel mount (its version, Barrel's "unknown" generation). */
    private long saveNew(Object... kv) {
        Map<String, Object> values = new LinkedHashMap<>();
        tx.executeWithoutResult(s -> {
            CameraLens prime = lenses.findById(PRIME).orElseThrow();
            long barrel = em.createQuery("select m.id from CameraLensMount m where m.sourceKey = 'mount:barrel'",
                    Long.class).getSingleResult();
            values.put("version", prime.getVersion().getId());
            values.put("mount", barrel);
            values.put("generation", em.createQuery(
                    "select g.id from CameraLensMountGeneration g where g.mount.id = :m", Long.class)
                    .setParameter("m", barrel).getSingleResult());
        });
        for (int i = 0; i < kv.length; i += 2) values.put((String) kv[i], kv[i + 1]);
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        d.setValues(values);
        long id = saveService.save(d).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> lenses.deleteById(id)));
        return id;
    }

    @Test
    void aZoomAndAPrimeAreSaved() {
        long zoom = saveNew("focalKind", "VARIOFOCAL", "focalFrom", 24.5, "focalTo", 70, "apertureFrom", 2.8,
                "apertureTo", 4);
        CameraLens z = lenses.findById(zoom).orElseThrow();
        assertEquals(FocalKind.VARIOFOCAL, z.getFocalKind());
        assertEquals(24.5, z.getFocalMin());
        assertEquals(70.0, z.getFocalMax());
        assertEquals(2.8, z.getLargestApertureWide());
        assertEquals(4.0, z.getLargestApertureTele());

        // The prime's "to" fields are hidden: saved empty although sent
        long prime = saveNew("focalKind", "UNIFOCAL", "focalFrom", 25.5, "focalTo", 70, "apertureFrom", 0.95,
                "apertureTo", 16);
        CameraLens p = lenses.findById(prime).orElseThrow();
        assertEquals(FocalKind.UNIFOCAL, p.getFocalKind());
        assertEquals(25.5, p.getFocalMin());
        assertNull(p.getFocalMax());
        assertNull(p.getLargestApertureTele());
    }

    @Test
    void aZoomNeedsFocalToAndALensNeedsAFocalKind() {
        String noTo = assertThrows(IllegalArgumentException.class,
                () -> saveNew("focalKind", "VARIOFOCAL", "focalFrom", 24.5)).getMessage();
        assertEquals("Field 'focalTo' is mandatory and must not be empty", noTo);
        String noKind = assertThrows(IllegalArgumentException.class, () -> saveNew("focalFrom", 24.5)).getMessage();
        assertEquals("Field 'focalKind' is mandatory and must not be empty", noKind);
    }

    @Test
    void aStoredZoomSwitchedToUnifocalAndBackKeepsItsFocalTo() {
        CameraLens before = lenses.findById(ZOOM).orElseThrow();
        undo.add(() -> tx.executeWithoutResult(s -> {
            CameraLens l = lenses.findById(ZOOM).orElseThrow();
            l.setFocalKind(before.getFocalKind());
            l.setFocalMax(before.getFocalMax());
            l.setLargestApertureTele(before.getLargestApertureTele());
        }));
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensForm");
        d.setEntityId(ZOOM);
        d.setValues(new LinkedHashMap<>(Map.of("focalKind", "VARIOFOCAL", "focalTo", 70)));
        saveService.save(d);
        assertEquals(70.0, lenses.findById(ZOOM).orElseThrow().getFocalMax());
        // Saved as a prime: "to" is emptied (K12 A)
        d.setValues(new LinkedHashMap<>(Map.of("focalKind", "UNIFOCAL", "focalTo", 70)));
        saveService.save(d);
        CameraLens after = lenses.findById(ZOOM).orElseThrow();
        assertNull(after.getFocalMax());
        assertNull(after.getLargestApertureTele());
    }

    // ── data fit (VR9, R5-2): every stored lens passes every focal rule ──

    @Test
    void everyStoredLensPassesTheFocalRulesAndTheMandatoryCheck() {
        Map<String, DataFormElement> all = form().getElements();
        List<DataFormElement> elements = List.of("focalKind", "focalFrom", "focalTo", "apertureFrom", "apertureTo")
                .stream().map(all::get).toList();
        List<String> failures = new ArrayList<>();
        Map<String, Integer> kinds = new TreeMap<>();
        TransactionTemplate readOnly = new TransactionTemplate(tx.getTransactionManager());
        readOnly.setReadOnly(true);
        readOnly.executeWithoutResult(s -> {
            List<CameraLens> rows = em.createQuery("select l from CameraLens l", CameraLens.class).getResultList();
            for (CameraLens row : rows) {
                kinds.merge(String.valueOf(row.getFocalKind()), 1, Integer::sum);
                ExpressionContext context = new ExpressionContext();
                context.put("editor", row);
                context.put("formState", Map.of());
                for (DataFormElement e : elements) {
                    if (e.getVisibilityRule() != null) {
                        Boolean visible = expressions.resolveBoolean(e.getVisibilityRule().getExpressionRef(), context);
                        if (visible == null) failures.add(row.getId() + " " + e.getCode() + ": visibility undecided");
                        if (!Boolean.TRUE.equals(visible)) {
                            if (value(row, e) != null) failures.add(row.getId() + " " + e.getCode() + ": hidden but filled");
                            continue;
                        }
                    }
                    if (e.isMandatory() && value(row, e) == null) {
                        failures.add(row.getId() + " " + e.getCode() + ": mandatory but empty");
                    }
                    if (e.getValidityRule() != null) {
                        ValidityOutcome o = expressions.resolveValidity(e.getValidityRule().getExpressionRef(), context);
                        if (!Boolean.TRUE.equals(o.valid())) {
                            failures.add(row.getId() + " " + e.getCode() + ": " + o.valid() + " " + o.message());
                        }
                    }
                }
            }
            em.clear();
        });
        assertEquals(List.of(), failures, "stored lenses that break a focal rule");
        assertEquals(Map.of("RANGE", 686, "UNIFOCAL", 8985, "UNKNOWN", 1106, "VARIOFOCAL", 3272), kinds, "since B3 (V0051)");
    }

    private static Object value(CameraLens row, DataFormElement e) {
        return switch (e.bindingPath()) {
            case "focalKind" -> row.getFocalKind();
            case "focalMin" -> row.getFocalMin();
            case "focalMax" -> row.getFocalMax();
            case "largestApertureWide" -> row.getLargestApertureWide();
            case "largestApertureTele" -> row.getLargestApertureTele();
            default -> throw new IllegalStateException("no value for " + e.bindingPath());
        };
    }
}
