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
import sciens.cyrodracs.appconfig.ViewNode;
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
 * Lens lines (lens model update, phase B10; lenses.md L18.11, L18.19 B10,
 * L18.33 Q2, LNP, LNS, LNB; decisions LM, ML, LKD, XF P3): V0061 imported the
 * 382 lines of the full export with their groups and members; V0062 shows
 * them in the list Lens Lines, the line form and the model form.
 */
@SpringBootTest
class LensLinesTest {

    static final String AF_I = "line:nikon:af-i";
    static final String AF_I_300 = "lens:af-i-nikkor-300mm-f2.8d-ed-if-1992";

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

    private long lineId(String key) {
        return tx.execute(s -> em.createQuery("select l.id from CameraLensLine l where l.sourceKey = :k", Long.class)
                .setParameter("k", key).getSingleResult());
    }

    private long modelId(String key) {
        return tx.execute(s -> em.createQuery("select m.id from CameraLensModel m where m.sourceKey = :k", Long.class)
                .setParameter("k", key).getSingleResult());
    }

    private DataForm form(String code) {
        return store.getAppConfig().getDataForms().get(code);
    }

    private static List<String> headers(List<TableColumn> columns) {
        return columns.stream().map(TableColumn::getHeader).toList();
    }

    private static ViewNode find(Collection<ViewNode> nodes, String code) {
        for (ViewNode n : nodes) {
            if (code.equals(n.getCode())) return n;
            ViewNode hit = find(n.getChildren(), code);
            if (hit != null) return hit;
        }
        return null;
    }

    // ── the data of V0061 ─────────────────────────────────────────

    @Test
    void theLinesOfTheExportArrivedWithTheirGroupsAndMembers() {
        assertEquals(382, count("select count(l) from CameraLensLine l"), "what lines.yaml gives (Q2)");
        assertEquals(224, count("select count(l) from CameraLensLine l"
                + " where l.kind = photracs.model.CameraLensLineKind.SERIES"));
        assertEquals(130, count("select count(l) from CameraLensLine l"
                + " where l.kind = photracs.model.CameraLensLineKind.GROUP"));
        assertEquals(28, count("select count(l) from CameraLensLine l"
                + " where l.kind = photracs.model.CameraLensLineKind.SYSTEM"));
        assertEquals(220, count("select count(l) from CameraLensLine l where l.parent is not null"));
        assertEquals(0, count("select count(l) from CameraLensLine l where l.parent is not null"
                + " and (l.parent.kind <> photracs.model.CameraLensLineKind.GROUP"
                + " or l.parent.producer <> l.producer)"), "a parent is a GROUP line of the same producer (ML)");
        assertEquals(3154, count("select count(m) from CameraLensLineMember m"));
        assertEquals(2517, count("select count(distinct m.model) from CameraLensLineMember m"));
        tx.executeWithoutResult(s -> {
            CameraLensLine l = em.createQuery("select l from CameraLensLine l where l.sourceKey = :k",
                    CameraLensLine.class).setParameter("k", AF_I).getSingleResult();
            assertEquals("AF-I", l.getName());
            assertEquals(CameraLensLineKind.SYSTEM, l.getKind());
            assertEquals("line:nikon:f-autofokus", l.getParent().getSourceKey());
            assertEquals("Nikon", l.getProducer().getCompany().getName());
            assertEquals(1992, l.getFromYear());
            assertEquals(6L, em.createQuery("select count(m) from CameraLensLineMember m where m.line = :l",
                    Long.class).setParameter("l", l).getSingleResult());
        });
    }

    // ── the screens of V0062 ──────────────────────────────────────

    @Test
    void theLineListFormAndTheModelForm() {
        ViewNode list = Objects.requireNonNull(find(store.getAppConfig().getViewTree().values(), "lensLines"));
        assertEquals("Lens Lines", list.getLabel());
        assertEquals(List.of("lenses", "lensModels", "lensLines"), find(store.getAppConfig().getViewTree().values(),
                "grpLenses").getChildren().stream().map(ViewNode::getCode).toList());
        assertEquals(List.of("Name", "Producer", "Kind", "Parent", "From", "To"),
                list.getTableColumns().stream().map(TableColumn::getHeader).toList());
        Map<String, DataFormElement> e = form("lensLineForm").getElements();
        assertEquals(List.of("producer", "name", "kind", "parent", "fromYear", "toYear", "note", "members", "lines"),
                List.copyOf(e.keySet()));
        assertEquals(DataFormElementType.SELECT, e.get("kind").getType());
        assertEquals("lensLineMemberForm", e.get("members").getDataFormRef());
        assertNull(e.get("lines").getDataFormRef(), "the lines of a group: read-only");
        long afi = lineId(AF_I);
        assertEquals(6, grids.getGridData("lensLineForm", "members", afi, Map.of(), 0, 50).totalCount());
        assertEquals(4, grids.getGridData("lensLineForm", "lines", lineId("line:nikon:f-autofokus"), Map.of(), 0, 50)
                .totalCount(), "AF-I, AF-S, AF-P and the IX series: the SYSTEM and SERIES lines of the group");

        Map<String, DataFormElement> m = form("lensModelForm").getElements();
        List<String> keys = List.copyOf(m.keySet());
        assertEquals(List.of("constructions", "lines", "builders", "relations", "relationsTo", "marketPrices"),
                keys.subList(keys.indexOf("constructions"), keys.size()));
        assertEquals(List.of("Line", "Kind", "Parent"), headers(m.get("lines").getTableColumns()));
        assertEquals("model", m.get("lines").getParentReference());
        var rows = grids.getGridData("lensModelForm", "lines", modelId(AF_I_300), Map.of(), 0, 50);
        assertEquals(1, rows.totalCount());
    }

    @Test
    void aModelIsAddedToALineOnTheModelForm() {
        long model = modelId("lens:af-nikkor-50mm-f1.8-1986");
        DataFormData d = new DataFormData();
        d.setDataFormCode("lensLineMemberForm");
        d.setValues(new LinkedHashMap<>(Map.of("line", lineId(AF_I))));
        d.setParent(new ParentLink("lensModelForm", "lines", model));
        long id = saveService.save(d).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensLineMember.class, id))));
        tx.executeWithoutResult(s -> {
            CameraLensLineMember mm = em.find(CameraLensLineMember.class, id);
            assertEquals(model, mm.getModel().getId());
            assertEquals(AF_I, mm.getLine().getSourceKey());
        });
        assertEquals(7, grids.getGridData("lensLineForm", "members", lineId(AF_I), Map.of(), 0, 50).totalCount());
    }
}
