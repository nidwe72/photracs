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
 * The lens setup of a construction (lens model update, phase B9; lenses.md
 * L18.10, L18.19 B9, L18.33 SUD, SUM, SUV; decision LS): V0059 copied the
 * surfaces, aspheric coefficients, zoom positions and gaps 1:1 from the
 * knowhowAi patents DB by design id (the export carries none); V0060 shows
 * them on the construction form, editable (UR).
 */
@SpringBootTest
class LensSetupDataTest {

    static final String NIKKOR_135 = "construction:af-dc-nikkor-135mm-f2-1990";
    static final String NIKKOR_70_300 = "construction:af-p-70-300mm-f4.5-5.6e-ed-vr-2017";
    static final String NIKKOR_28 = "construction:af-nikkor-28mm-f1.4d-1993";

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

    // ── the data of V0059 ─────────────────────────────────────────

    @Test
    void theSetupOfTheDesignsArrivedOneToOne() {
        assertEquals(28733, count("select count(s) from CameraLensSurface s"));
        assertEquals(9391, count("select count(a) from CameraLensAsphericCoefficient a"));
        assertEquals(2356, count("select count(p) from CameraLensZoomPosition p"));
        assertEquals(9430, count("select count(g) from CameraLensZoomGap g"));
        assertEquals(1347, count("select count(distinct s.construction) from CameraLensSurface s"),
                "every design construction of B8, no bare one");
        assertEquals(0, count("select count(s) from CameraLensSurface s where s.construction.sourceKey"
                + " like 'construction:bare:%'"));
        tx.executeWithoutResult(s -> {
            List<CameraLensSurface> surfaces = em.createQuery("select s from CameraLensSurface s"
                    + " where s.construction.sourceKey = :k order by s.surfaceIndex", CameraLensSurface.class)
                    .setParameter("k", NIKKOR_135).getResultList();
            assertEquals(14, surfaces.size());
            CameraLensSurface first = surfaces.get(0);
            assertEquals(1, first.getSurfaceIndex());
            assertEquals(58.0, first.getRadius());
            assertEquals(14.5, first.getThickness());
            assertEquals(1.620409, first.getNd());
            assertEquals(60.14, first.getVd());
            assertFalse(first.getStop());
            assertNull(first.getConic(), "spherical");
            assertTrue(surfaces.get(7).getStop(), "surface 8 is the stop");
            assertNull(surfaces.get(2).getNd(), "air behind surface 3");
            CameraLensSurface asph = em.createQuery("select s from CameraLensSurface s"
                    + " where s.construction.sourceKey = :k and s.surfaceIndex = 17", CameraLensSurface.class)
                    .setParameter("k", NIKKOR_28).getSingleResult();
            assertEquals(-46.473, asph.getRadius());
            assertEquals(0.974, asph.getConic());
            List<Double> a = em.createQuery("select a.coefficient from CameraLensAsphericCoefficient a"
                    + " where a.surface = :s order by a.power", Double.class).setParameter("s", asph).getResultList();
            assertEquals(List.of(1.644e-05, 1.61e-08, 1.721e-11, -6.229e-14), a);
            List<CameraLensZoomPosition> pos = em.createQuery("select p from CameraLensZoomPosition p"
                    + " where p.construction.sourceKey = :k order by p.position", CameraLensZoomPosition.class)
                    .setParameter("k", NIKKOR_70_300).getResultList();
            assertEquals(List.of(72.1, 100.0, 292.0), pos.stream().map(CameraLensZoomPosition::getFocal).toList());
            assertEquals(39.12, pos.get(0).getBackFocus());
            assertNull(pos.get(0).getFNumber());
            assertEquals(4L, em.createQuery("select count(g) from CameraLensZoomGap g where g.zoomPosition = :p",
                    Long.class).setParameter("p", pos.get(0)).getSingleResult());
        });
    }

    // ── the screens of V0060 ──────────────────────────────────────

    @Test
    void theConstructionFormShowsItsSurfacesAndZoomPositions() {
        Map<String, DataFormElement> e = form("constructionForm").getElements();
        assertEquals(List.of("name", "elementCount", "groupCount", "type", "typeCertainty", "designer", "note",
                "features", "patents", "models", "surfaces", "zoomPositions"), List.copyOf(e.keySet()));
        DataFormElement surfaces = e.get("surfaces");
        assertEquals(DataFormElementType.GRID, surfaces.getType());
        assertEquals("construction", surfaces.getParentReference());
        assertEquals("constructionSurfaceForm", surfaces.getDataFormRef());
        assertEquals(List.of("No.", "Radius", "Thickness", "nd", "vd", "Semi-diameter", "Stop", "Mirror", "Conic"),
                headers(surfaces.getTableColumns()));
        assertEquals("zoomPositionForm", e.get("zoomPositions").getDataFormRef());
        assertEquals(List.of("Position", "Focal", "Back focus", "f-number"),
                headers(e.get("zoomPositions").getTableColumns()));
        assertEquals(List.of("construction", "surfaceIndex", "radius", "thickness", "nd", "vd", "semiDiameter", "stop",
                "mirror", "conic", "extra", "asphericCoefficients"),
                List.copyOf(form("constructionSurfaceForm").getElements().keySet()));
        assertEquals("asphericCoefficientForm",
                form("constructionSurfaceForm").getElements().get("asphericCoefficients").getDataFormRef());
        assertEquals(List.of("construction", "position", "focal", "backFocus", "fNumber", "gaps"),
                List.copyOf(form("zoomPositionForm").getElements().keySet()));
        assertEquals(List.of("zoomPosition", "surfaceIndex", "distance"),
                List.copyOf(form("zoomGapForm").getElements().keySet()));

        var rows = grids.getGridData("constructionForm", "surfaces", constructionId(NIKKOR_135), Map.of(), 0, 50);
        assertEquals(14, rows.totalCount());
        assertEquals(58.0, ((Number) rows.items().get(0).get("radius")).doubleValue());
        var zoom = grids.getGridData("constructionForm", "zoomPositions", constructionId(NIKKOR_70_300), Map.of(),
                0, 50);
        assertEquals(3, zoom.totalCount());
        assertEquals(292.0, ((Number) zoom.items().get(2).get("focal")).doubleValue());
        long position = ((Number) zoom.items().get(0).get("id")).longValue();
        assertEquals(4, grids.getGridData("zoomPositionForm", "gaps", position, Map.of(), 0, 50).totalCount());
    }

    @Test
    void aSurfaceAndItsCoefficientAreAddedOnTheConstructionForm() {
        long construction = constructionId(NIKKOR_135);
        DataFormData s = new DataFormData();
        s.setDataFormCode("constructionSurfaceForm");
        s.setValues(new LinkedHashMap<>(Map.of("surfaceIndex", 15, "radius", -120.5, "thickness", 2.0,
                "nd", 1.5168, "vd", 64.2, "stop", false, "mirror", false)));
        s.setParent(new ParentLink("constructionForm", "surfaces", construction));
        long sid = saveService.save(s).getEntityId();
        undo.add(() -> tx.executeWithoutResult(x -> em.remove(em.find(CameraLensSurface.class, sid))));
        DataFormData a = new DataFormData();
        a.setDataFormCode("asphericCoefficientForm");
        a.setValues(new LinkedHashMap<>(Map.of("power", 4, "coefficient", 2.5e-6)));
        a.setParent(new ParentLink("constructionSurfaceForm", "asphericCoefficients", sid));
        long aid = saveService.save(a).getEntityId();
        undo.add(() -> tx.executeWithoutResult(x -> em.remove(em.find(CameraLensAsphericCoefficient.class, aid))));
        tx.executeWithoutResult(x -> {
            CameraLensSurface saved = em.find(CameraLensSurface.class, sid);
            assertEquals(construction, saved.getConstruction().getId());
            assertEquals(-120.5, saved.getRadius());
            CameraLensAsphericCoefficient c = em.find(CameraLensAsphericCoefficient.class, aid);
            assertEquals(sid, c.getSurface().getId());
            assertEquals(2.5e-6, c.getCoefficient());
        });
        assertEquals(15, grids.getGridData("constructionForm", "surfaces", construction, Map.of(), 0, 50).totalCount());
    }
}
