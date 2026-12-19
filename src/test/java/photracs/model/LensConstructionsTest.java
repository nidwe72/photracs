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
import sciens.cyrodracs.appconfig.ParentLink;
import sciens.cyrodracs.appconfig.TableColumn;
import sciens.cyrodracs.appconfig.ValidityResult;
import sciens.cyrodracs.appconfig.ViewNode;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.GridDataService;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Constructions, construction types, features and patents (lens model update,
 * phase B8; lenses.md L18.10, L18.19 B8, L18.32 NH, L18.33; decisions LS, SG,
 * CT, PC, MP, NM, EG, XF P5, NH). V0056 imported them from the full export
 * and made bare constructions for the photracs models with counts; V0057
 * shows them; V0058 dropped the model's counts and design text, so the
 * model shows its counts only through its constructions.
 */
@SpringBootTest
class LensConstructionsTest {

    static final String NIKKOR_135 = "lens:af-dc-nikkor-135mm-f2-1990";
    static final String NIKKOR_50 = "lens:af-nikkor-50mm-f1.8-1986";
    static final String FD_300 = "lens:canon-fd-300mm-f5.6-1971";

    @Autowired AppConfigStore store;
    @Autowired DataFormSaveService saveService;
    @Autowired DataFormPersistenceService persistence;
    @Autowired GridDataService grids;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private long count(String jpql) {
        return tx.execute(s -> em.createQuery(jpql, Long.class).getSingleResult());
    }

    private long modelId(String key) {
        return tx.execute(s -> em.createQuery("select m.id from CameraLensModel m where m.sourceKey = :k", Long.class)
                .setParameter("k", key).getSingleResult());
    }

    private long constructionId(String key) {
        return tx.execute(s -> em.createQuery("select c.id from CameraLensConstruction c where c.sourceKey = :k",
                Long.class).setParameter("k", key).getSingleResult());
    }

    private DataForm form(String code) {
        return store.getAppConfig().getDataForms().get(code);
    }

    private static List<String> headers(List<TableColumn> columns) {
        return columns.stream().map(TableColumn::getHeader).toList();
    }

    private ViewNode view(String code) {
        return Objects.requireNonNull(find(store.getAppConfig().getViewTree().values(), code), code);
    }

    private static ViewNode find(Collection<ViewNode> nodes, String code) {
        for (ViewNode n : nodes) {
            if (code.equals(n.getCode())) return n;
            ViewNode hit = find(n.getChildren(), code);
            if (hit != null) return hit;
        }
        return null;
    }

    // ── the data of V0056 ─────────────────────────────────────────

    @Test
    void theExportArrivedWithBareConstructionsForThePhotracsModels() {
        assertEquals(53, count("select count(t) from CameraLensConstructionType t"));
        assertEquals(47, count("select count(t) from CameraLensConstructionType t where t.parent is not null"));
        assertEquals(8, count("select count(f) from CameraLensFeature f"));
        assertEquals(1244, count("select count(p) from Patent p"));
        assertEquals(261, count("select count(p) from Patent p where p.kindCode is not null"));
        assertEquals(5421, count("select count(c) from CameraLensConstruction c"),
                "1,347 designs + 3,929 bare ones of the export + 145 bare ones for photracs models (EG)");
        assertEquals(737, count("select count(f) from CameraLensConstructionFeature f"));
        assertEquals(1276, count("select count(p) from CameraLensConstructionPatent p"));
        assertEquals(5633, count("select count(l) from CameraLensModelConstruction l"));
        assertEquals(209, count("select count(l) from CameraLensModelConstruction l"
                + " where l.kind = photracs.model.CameraLensModelConstructionKind.TYPE_EXAMPLE"));
        assertEquals(24, count("select count(l) from CameraLensModelConstruction l"
                + " where l.note like 'Old photracs counts of the model: %'"), "the 22 differing models (NHD)");
        assertEquals(85, count("select count(c) from CameraLensConstruction c"
                + " where c.note like '%Old photracs design text: %'"), "the 93 real design texts (DTX; shared ones once)");
        tx.executeWithoutResult(s -> {
            CameraLensConstruction c = em.find(CameraLensConstruction.class,
                    constructionId("construction:af-dx-fisheye-nikkor-10.5mm-f2.8g-ed-2003"));
            assertEquals("af-dx-fisheye-nikkor-10.5mm-f2.8g-ed-2003", c.getName(), "the design id (CN)");
            assertEquals(10, c.getElementCount());
            assertEquals(7, c.getGroupCount());
            CameraLensConstructionPatent p = em.createQuery("select p from CameraLensConstructionPatent p"
                    + " where p.construction = :c", CameraLensConstructionPatent.class).setParameter("c", c)
                    .getSingleResult();
            assertEquals("patent:US7161746", p.getPatent().getSourceKey());
            assertEquals("2", p.getExampleNumber());
            CameraLensConstructionType zoom = em.createQuery("select t from CameraLensConstructionType t"
                    + " where t.sourceKey = 'ctype:euryscope'", CameraLensConstructionType.class).getSingleResult();
            assertEquals("ctype:aplanat", zoom.getParent().getSourceKey());
        });
    }

    @Test
    void theModelKeepsWhatItSaidAboutItsConstruction() {
        tx.executeWithoutResult(s -> {
            // a differing model: the construction's counts stay, the model's old ones in the link note (NH, NHD)
            CameraLensModelConstruction l = em.createQuery("select l from CameraLensModelConstruction l"
                    + " where l.model.sourceKey = :k", CameraLensModelConstruction.class)
                    .setParameter("k", NIKKOR_50).getSingleResult();
            assertEquals(5, l.getConstruction().getElementCount());
            assertEquals("Old photracs counts of the model: 6/5", l.getNote());
            // the refuted links as a note on the model (PC)
            String note = em.createQuery("select m.note from CameraLensModel m where m.sourceKey = :k", String.class)
                    .setParameter("k", FD_300).getSingleResult();
            assertTrue(note.startsWith("Refuted construction jp1972-008749_example03p"), note);
        });
    }

    // ── the screens of V0057 ──────────────────────────────────────

    @Test
    void theModelFormShowsTheCountsThroughItsConstructions() {
        Map<String, DataFormElement> e = form("lensModelForm").getElements();
        for (String gone : List.of("elements", "groups", "design")) assertNull(e.get(gone), gone);
        DataFormElement cons = e.get("constructions");
        assertEquals("model", cons.getParentReference());
        assertEquals("lensModelConstructionForm", cons.getDataFormRef());
        assertEquals(List.of("Construction", "Kind", "Elements", "Groups", "Type", "Certainty", "Note"),
                headers(cons.getTableColumns()));
        long id = modelId(NIKKOR_135);
        var data = grids.getGridData("lensModelForm", "constructions", id, Map.of(), 0, 50);
        assertEquals(1, data.totalCount());
        assertEquals(List.of("model", "construction", "kind", "certainty", "note"),
                List.copyOf(form("lensModelConstructionForm").getElements().keySet()));
    }

    @Test
    void theConstructionFormListsAndMasterData() {
        Map<String, DataFormElement> e = form("constructionForm").getElements();
        assertEquals(List.of("name", "elementCount", "groupCount", "type", "typeCertainty", "designer", "note",
                "features", "patents", "models", "surfaces", "zoomPositions"), List.copyOf(e.keySet()));
        assertEquals(DataFormElementType.ENTITY_SELECT, e.get("type").getType());
        assertNull(e.get("models").getDataFormRef(), "models using it: read-only (L18.25)");
        assertEquals("constructionPatentForm", e.get("patents").getDataFormRef());
        assertEquals(List.of("Patent", "Example"), headers(e.get("patents").getTableColumns()));
        assertEquals(List.of("name", "parent", "fromYear", "note"),
                List.copyOf(form("constructionTypeForm").getElements().keySet()));
        assertEquals(List.of("country", "number", "kindCode", "rawNumber", "assignee", "inventor", "filedDate",
                "grantedDate", "link", "note"), List.copyOf(form("patentForm").getElements().keySet()));
        assertEquals(List.of("constructions", "constructionTypes", "patents"),
                view("grpConstruction").getChildren().stream().map(ViewNode::getCode).toList());
        assertEquals("Construction", view("grpConstruction").getLabel());
        assertEquals(List.of("Name", "Elements", "Groups", "Type", "Designer"),
                view("constructions").getTableColumns().stream().map(TableColumn::getHeader).toList());
        assertNotNull(find(view("grpMasterData").getChildren(), "lensFeatures"));
        long models = grids.getGridData("constructionForm", "models",
                constructionId("construction:af-dc-nikkor-135mm-f2-1990"), Map.of(), 0, 50).totalCount();
        assertEquals(1, models);
    }

    @Test
    void theCountRuleMovedToTheConstruction() {
        long id = constructionId("construction:af-dc-nikkor-135mm-f2-1990");
        DataFormData d = new DataFormData();
        d.setDataFormCode("constructionForm");
        d.setEntityId(id);
        d.setValues(new LinkedHashMap<>(Map.of("elementCount", 0, "groupCount", 0)));
        Map<String, String> out = new LinkedHashMap<>();
        for (ValidityResult r : persistence.check(d)) out.put(r.getElement(), r.getMessage());
        assertEquals(Map.of("elementCount", "At least 1.", "groupCount", "At least 1."), out);
    }

    @Test
    void aConstructionIsLinkedToAModelOnTheModelForm() {
        long model = modelId(FD_300);
        long construction = constructionId("construction:us004324458_example03p");
        DataFormData link = new DataFormData();
        link.setDataFormCode("lensModelConstructionForm");
        link.setValues(new LinkedHashMap<>(Map.of("construction", construction, "kind", "TYPE_EXAMPLE",
                "certainty", "GUESSED", "note", "test")));
        link.setParent(new ParentLink("lensModelForm", "constructions", model));
        long id = saveService.save(link).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensModelConstruction.class, id))));
        tx.executeWithoutResult(s -> {
            CameraLensModelConstruction l = em.find(CameraLensModelConstruction.class, id);
            assertEquals(model, l.getModel().getId());
            assertEquals(CameraLensModelConstructionKind.TYPE_EXAMPLE, l.getKind());
            assertEquals(Certainty.GUESSED, l.getCertainty());
        });
        assertEquals(2, grids.getGridData("lensModelForm", "constructions", model, Map.of(), 0, 50).totalCount());
    }
}
