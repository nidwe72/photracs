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
import sciens.cyrodracs.appconfig.TableColumn;
import sciens.cyrodracs.appconfig.ValidityResult;
import sciens.cyrodracs.appconfig.ViewNode;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.expression.ExpressionContext;
import sciens.cyrodracs.expression.ExpressionResolver;
import sciens.cyrodracs.expression.ValidityOutcome;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The lens model form and the two lens lists after V0018/V0019 (topic
 * CW51A, phase W8; lenses.md L17.8; the approved W4 mock-ups, decisions
 * N3-N11). Focal kind, focal and apertures moved to the lens form in lens
 * model update A3b-2 (V0033): {@link LensFocalFormTest}. Real rows of the snapshot: 202 "Sony Carl Zeiss Vario-Sonnar
 * T* 24–70 mm f/2,8 ZA SSM" (ZOOM, VARIOFOCAL 24–70, f/2.8–2.8, 17/13),
 * 80 "7Artisans 25 mm f/0,95" (UNIFOCAL 25, f/0.95), 1824 "Dagor" (RANGE
 * 40–900, note "Focal: ca. 40–900"). Saved records are put back or
 * deleted afterwards.
 */
@SpringBootTest
class LensModelFormTest {

    private static final long ZOOM = 202L;

    @Autowired AppConfigStore store;
    @Autowired ExpressionResolver expressions;
    @Autowired DataFormPersistenceService persistence;
    @Autowired CameraLensModelRepository models;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private DataForm form() {
        return store.getAppConfig().getDataForms().get("lensModelForm");
    }

    // ── order and configuration (V0019, R6-4) ─────────────────────────

    @Test
    void theFormElementsAreInMockUpOrder() {
        assertEquals(List.of("producer", "company", "soldUnder", "name", "kind", "summary", "description", "fromEarliest", "fromLatest", "fromCirca", "toEarliest", "toLatest", "toOngoing",
                "datingCertainty", "datingReason", "format", "imageCircleMm", "converterFactor", "note", "milestone",
                "milestoneReason", "versions", "lenses", "names", "constructions", "lines", "builders", "relations", "relationsTo", "marketPrices"), List.copyOf(form().getElements().keySet()));
    }

    private static List<String> headers(ViewNode view) {
        return view.getTableColumns().stream().map(TableColumn::getHeader).toList();
    }

    /** The view with this code anywhere in the tree: the lists sit in menu groups (V0023). */
    private ViewNode view(String code) {
        return java.util.Objects.requireNonNull(find(store.getAppConfig().getViewTree().values(), code), code);
    }

    private static ViewNode find(java.util.Collection<ViewNode> nodes, String code) {
        for (ViewNode n : nodes) {
            if (code.equals(n.getCode())) return n;
            ViewNode hit = find(n.getChildren(), code);
            if (hit != null) return hit;
        }
        return null;
    }

    @Test
    void theListsShowNumberColumnsAndTheNoteInTheDecidedOrder() {
        // the focal columns moved to the lens list in A3b-2 (V0033)
        assertEquals(List.of("Producer", "Lens", "Kind", "From", "Dating certainty", "Note"), headers(view("lensModels")));
        assertEquals(List.of("Producer", "Lens", "Mount", "Application area", "Focal kind", "Focal from", "Focal to",
                "Aperture from", "Aperture to", "Kind", "From", "Note"), headers(view("lenses")));
        assertEquals(List.of("producer.company.name", "name", "kind", "fromEarliest", "datingCertainty", "note"),
                view("lensModels").getTableColumns().stream().map(TableColumn::getKey).toList());
    }

    @Test
    void theMovedElementsKeptTheirEarlierSettings() {
        Map<String, DataFormElement> e = form().getElements();
        assertEquals(DataFormElementType.SELECT, e.get("kind").getType(), "V0015");
        assertTrue(e.get("kind").canWrite(), "V0015");
        // the counts and the design text left the model in B8 (NH, V0057 / V0058): read-only through the construction
        for (String gone : List.of("elements", "groups", "design")) assertNull(e.get(gone), gone);
        // a read-only overview since A3c-2 (V0035, IL): no row form, rows through version.model
        assertNull(e.get("lenses").getDataFormRef());
        assertEquals("version.model", e.get("lenses").getParentReference());
        // Version and Generation since A3a-2 (V0031, mock-up MA3A = A)
        assertEquals(6, e.get("lenses").getTableColumns().size());
    }

    // ── messages (N10) ────────────────────────────────────────────────

    private Map<String, String> check(Long id, Object... kv) {
        Map<String, Object> values = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) values.put((String) kv[i], kv[i + 1]);
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensModelForm");
        d.setEntityId(id);
        d.setValues(values);
        Map<String, String> out = new LinkedHashMap<>();
        for (ValidityResult r : persistence.check(d)) out.put(r.getElement(), r.getMessage());
        return out;
    }

    /** Focal and aperture moved to the lens form in A3b-2 (V0033, LensFocalFormTest); the count rules moved to the
     *  construction form in B8 (V0057, LensConstructionsTest). */
    @Test
    void theFocalElementsAreGone() {
        assertEquals(Map.of(), check(ZOOM));
        Map<String, DataFormElement> e = form().getElements();
        for (String gone : List.of("focalKind", "focalFrom", "focalTo", "apertureFrom", "apertureTo", "focal", "aperture")) {
            assertNull(e.get(gone), gone);
        }
        assertFalse(e.get("company").isEditable());
        assertEquals("producer.company.name", e.get("company").bindingPath());
        assertEquals(List.of("producer"), List.copyOf(e.get("company").getReloadOnChangeOf()));
        assertEquals(DataFormElementType.TEXTAREA, e.get("note").getType());
        assertTrue(store.getIssues().stream().noneMatch(i -> i.toString().contains("lensModel")),
                store.getIssues().toString());
    }

    // ── data fit (VR9, R5-2): every stored row passes every rule ──────

    @Test
    void everyStoredLensModelPassesEveryRuleAndTheMandatoryCheck() {
        DataForm form = form();
        List<DataFormElement> elements = List.copyOf(form.getElements().values());
        List<String> failures = new ArrayList<>();
        TransactionTemplate readOnly = new TransactionTemplate(tx.getTransactionManager());
        readOnly.setReadOnly(true);
        readOnly.executeWithoutResult(s -> {
            List<CameraLensModel> rows = em.createQuery("select m from CameraLensModel m", CameraLensModel.class)
                    .getResultList();
            for (CameraLensModel row : rows) {
                ExpressionContext context = new ExpressionContext();
                context.put("editor", row);
                context.put("formState", Map.of());
                for (DataFormElement e : elements) {
                    if (!e.canWrite()) continue;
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
        assertEquals(List.of(), failures, "stored lens models that break a rule");
    }

    private static Object value(CameraLensModel row, DataFormElement e) {
        Object v = switch (e.bindingPath()) {
            case "producer" -> row.getProducer();
            case "name" -> row.getName();
            case "kind" -> row.getKind();
            case "fromEarliest" -> row.getFromEarliest();
            case "fromLatest" -> row.getFromLatest();
            case "fromCirca" -> row.getFromCirca();
            case "toEarliest" -> row.getToEarliest();
            case "toLatest" -> row.getToLatest();
            case "toOngoing" -> row.getToOngoing();
            case "datingCertainty" -> row.getDatingCertainty();
            case "datingReason" -> row.getDatingReason();
            case "note" -> row.getNote();
            case "milestone" -> row.getMilestone();
            case "converterFactor" -> row.getConverterFactor();
            default -> throw new IllegalStateException("no value for " + e.bindingPath());
        };
        return v instanceof String str && str.isBlank() ? null : v;
    }
}
