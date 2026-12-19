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
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.GridDataService;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Names, model texts and model relations (lens model update, phase B7;
 * lenses.md L18.4, L18.11, L18.19 B7; decisions ND, SF, DS, DS2, MV, LN).
 * V0047 imported them from {@code lens_model.yaml} of the full export; V0048
 * shows them on the model form with a name table and a relation table.
 */
@SpringBootTest
class LensModelTextsAndRelationsTest {

    static final String SUMMICRON_1976 = "lens:summicron-r-50mm-f2-1976";
    static final String SUMMICRON_1964 = "lens:summicron-r-50mm-f2-1964";

    @Autowired AppConfigStore store;
    @Autowired DataFormSaveService saveService;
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

    private DataForm form(String code) {
        return store.getAppConfig().getDataForms().get(code);
    }

    // ── the data of V0047 ─────────────────────────────────────────

    @Test
    void everyModelHasASummaryAndTheExportTextsArrived() {
        assertEquals(7999, count("select count(m) from CameraLensModel m where m.summary is not null"));
        assertEquals(2701, count("select count(m) from CameraLensModel m where m.description is not null"));
        assertEquals(1545, count("select count(m) from CameraLensModel m where m.note is not null and m.note <> ''"),
                "+ 35 models whose first note is a refuted construction link (41 in all; B8, V0056, PC)");
        assertEquals(662, count("select count(m) from CameraLensModel m where m.milestone = true"));
        assertEquals(611, count("select count(m) from CameraLensModel m where m.milestoneReason is not null"));
        tx.executeWithoutResult(s -> {
            CameraLensModel m = em.find(CameraLensModel.class, modelId(SUMMICRON_1976));
            assertEquals("Summicron-R 50 mm f/2", m.getName(), "the name is never overwritten (ND)");
            assertTrue(m.getSummary().startsWith("Redesigned Summicron standard lens"), m.getSummary());
            assertTrue(m.getDescription().startsWith("Newly computed standard lens"), m.getDescription());
        });
    }

    @Test
    void anOldFocalNoteKeepsItsTextAndGetsTheExportNoteAppended() {
        tx.executeWithoutResult(s -> {
            String note = em.createQuery("select m.note from CameraLensModel m where m.sourceKey = :k", String.class)
                    .setParameter("k", "lens:berthiot-nebulor-f4.9-1912").getSingleResult();
            assertEquals("Focal: nicht belegt · Florian's patent FR 456 434 describes a similar construction.", note);
        });
    }

    @Test
    void theNameListAndTheRelationsArrived() {
        assertEquals(1147, count("select count(n) from CameraLensModelName n"), "579 of B7 + 568 order codes of B3 (V0051)");
        assertEquals(568, count("select count(n) from CameraLensModelName n where n.version is not null"
                + " and n.kind = photracs.model.CameraLensModelNameKind.CODE and n.model = n.version.model"));
        assertEquals(351, count("select count(n) from CameraLensModelName n where n.kind = photracs.model.CameraLensModelNameKind.CATALOGUE"));
        assertEquals(419, count("select count(r) from CameraLensModelRelation r"));
        assertEquals(295, count("select count(r) from CameraLensModelRelation r where r.kind = photracs.model.CameraLensModelRelationKind.SUCCESSOR"));
        assertEquals(106, count("select count(r) from CameraLensModelRelation r where r.toModel is null"));
        assertEquals(0, count("select count(r) from CameraLensModelRelation r where r.toModel is null and r.toCompany is null"));
        tx.executeWithoutResult(s -> {
            CameraLensModelRelation r = em.createQuery("select r from CameraLensModelRelation r "
                    + "where r.fromModel.sourceKey = :k", CameraLensModelRelation.class)
                    .setParameter("k", SUMMICRON_1976).getSingleResult();
            assertEquals(CameraLensModelRelationKind.SUCCESSOR, r.getKind());
            assertEquals(SUMMICRON_1964, r.getToModel().getSourceKey());
            assertNull(r.getToCompany());
            CameraLensModelRelation cooke = em.createQuery("select r from CameraLensModelRelation r "
                    + "where r.fromModel.sourceKey = 'lens:balbreck-cooke-lens-1897'", CameraLensModelRelation.class)
                    .getSingleResult();
            assertEquals(CameraLensModelRelationKind.LICENSED, cooke.getKind());
            assertNull(cooke.getToModel());
            assertEquals("maker:cooke", cooke.getToCompany().getSourceKey());
            assertEquals(Certainty.SURE, cooke.getCertainty());
        });
    }

    // ── the screens of V0048 ──────────────────────────────────────

    @Test
    void theModelFormShowsTextsNamesAndRelations() {
        Map<String, DataFormElement> e = form("lensModelForm").getElements();
        assertEquals(DataFormElementType.INPUT_STRING, e.get("summary").getType());
        assertEquals(DataFormElementType.TEXTAREA, e.get("description").getType());
        assertEquals(DataFormElementType.INPUT_STRING, e.get("milestoneReason").getType());
        DataFormElement names = e.get("names");
        assertEquals("model", names.getParentReference());
        assertEquals("lensModelNameForm", names.getDataFormRef());
        assertEquals(List.of("Name", "Kind", "From", "To", "Note"),
                names.getTableColumns().stream().map(TableColumn::getHeader).toList());
        DataFormElement relations = e.get("relations");
        assertEquals("fromModel", relations.getParentReference());
        assertEquals("lensModelRelationForm", relations.getDataFormRef());
        assertEquals(List.of("Kind", "To model", "To company", "Certainty", "Note"),
                relations.getTableColumns().stream().map(TableColumn::getHeader).toList());
        assertEquals(List.of("model", "name", "kind", "fromYear", "toYear", "note"),
                List.copyOf(form("lensModelNameForm").getElements().keySet()));
        assertEquals(List.of("fromModel", "kind", "toModel", "toCompany", "certainty", "note"),
                List.copyOf(form("lensModelRelationForm").getElements().keySet()));
        assertEquals("modelRelationTargetValid",
                form("lensModelRelationForm").getElements().get("toModel").getValidityRule().getExpressionRef());
        long id = modelId(SUMMICRON_1976);
        assertEquals(1, grids.getGridData("lensModelForm", "relations", id, Map.of(), 0, 50).totalCount());
    }

    /**
     * LB6 (V0066, LQ2): the model form's read-only table of the relations
     * other models name it in. Model 106 "7Artisans 7,5 mm f/2,8 Fisheye" is
     * the target of relation 1 (SUCCESSOR, from model 105 "… ED Fisheye II").
     */
    @Test
    void theModelFormShowsTheRelationsToTheModelReadOnly() {
        DataFormElement to = form("lensModelForm").getElements().get("relationsTo");
        assertEquals(DataFormElementType.GRID, to.getType());
        assertEquals("toModel", to.getParentReference());
        assertNull(to.getDataFormRef(), "no row form: a relation is added on the model that carries it");
        assertTrue(to.readOnlyGrid());
        assertEquals("relationsToModel", to.getEntityProviderRef());
        assertEquals(List.of("Kind", "From model", "Certainty", "Note"),
                to.getTableColumns().stream().map(TableColumn::getHeader).toList());
        GridDataService.GridPagedResult rows = grids.getGridData("lensModelForm", "relationsTo", 106L, Map.of(), 0, 50);
        assertEquals(1, rows.totalCount());
        Map<String, Object> row = rows.items().get(0);
        assertEquals(1L, ((Number) row.get("id")).longValue());
        assertEquals("SUCCESSOR", String.valueOf(row.get("kind")));
        assertTrue(String.valueOf(row.get("fromModel")).contains("ED Fisheye II"), String.valueOf(row.get("fromModel")));
        assertEquals(0, grids.getGridData("lensModelForm", "relationsTo", null, Map.of(), 0, 50).totalCount(),
                "an unsaved model has no rows");
        String refused = assertThrows(IllegalArgumentException.class,
                () -> grids.deleteGridEntity("lensModelForm", "relationsTo", 1L)).getMessage();
        assertEquals("Table 'relationsTo' of form 'lensModelForm' is read-only", refused);
        assertEquals(1L, count("select count(r) from CameraLensModelRelation r where r.id = 1"));
        assertTrue(store.getIssues().stream().noneMatch(i -> i.toString().contains("relationsTo")),
                store.getIssues().toString());
    }

    @Test
    void aNameAndARelationAreAddedOnTheModelFormAndARelationNeedsATarget() {
        long from = modelId(SUMMICRON_1976);
        long to = modelId(SUMMICRON_1964);

        DataFormData name = new DataFormData();
        name.setDataFormCode("lensModelNameForm");
        name.setValues(new LinkedHashMap<>(Map.of("name", "Summicron-R 2/50 (test)", "kind", "ENGRAVED",
                "fromYear", 1976)));
        name.setParent(new ParentLink("lensModelForm", "names", from));
        long nameId = saveService.save(name).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensModelName.class, nameId))));
        tx.executeWithoutResult(s -> {
            CameraLensModelName n = em.find(CameraLensModelName.class, nameId);
            assertEquals(from, n.getModel().getId());
            assertEquals(CameraLensModelNameKind.ENGRAVED, n.getKind());
        });

        DataFormData rel = new DataFormData();
        rel.setDataFormCode("lensModelRelationForm");
        rel.setValues(new LinkedHashMap<>(Map.of("kind", "UNCLEAR", "toModel", to, "certainty", "GUESSED",
                "note", "test")));
        rel.setParent(new ParentLink("lensModelForm", "relations", from));
        long relId = saveService.save(rel).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensModelRelation.class, relId))));
        assertEquals(2, grids.getGridData("lensModelForm", "relations", from, Map.of(), 0, 50).totalCount());

        DataFormData none = new DataFormData();
        none.setDataFormCode("lensModelRelationForm");
        none.setValues(new LinkedHashMap<>(Map.of("kind", "UNCLEAR", "certainty", "UNKNOWN")));
        none.setParent(new ParentLink("lensModelForm", "relations", from));
        String message = assertThrows(RuntimeException.class, () -> saveService.save(none)).getMessage();
        assertTrue(message.contains("Choose the model, or at least its company."), message);

        DataFormData self = new DataFormData();
        self.setDataFormCode("lensModelRelationForm");
        self.setValues(new LinkedHashMap<>(Map.of("kind", "UNCLEAR", "toModel", from, "certainty", "UNKNOWN")));
        self.setParent(new ParentLink("lensModelForm", "relations", from));
        message = assertThrows(RuntimeException.class, () -> saveService.save(self)).getMessage();
        assertTrue(message.contains("cannot be related to itself"), message);
    }
}
