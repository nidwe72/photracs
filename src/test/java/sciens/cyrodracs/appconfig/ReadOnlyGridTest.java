package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.GridDataService;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Read-only tables (lens bug fix LB3, LQ1, LQ3; `gridElement.md` G9.8.4): a
 * GRID whose {@code Editable} is false only shows its rows. V0065 made the
 * model's lens list, the construction's model list and the line group's line
 * list read-only. The server refuses a delete of their rows and a row added
 * through them (pending or with a parent link); the frontend shows no "+",
 * edit or delete icon (grid_row_form_test.dart). Nothing is changed here.
 */
@SpringBootTest
class ReadOnlyGridTest {

    @Autowired AppConfigStore store;
    @Autowired GridDataService grids;
    @Autowired DataFormSaveService saveService;

    private DataFormElement element(String form, String code) {
        return store.getAppConfig().getDataForms().get(form).getElements().get(code);
    }

    @Test
    void theThreeListsAreReadOnlyAndTheOtherTablesAreNot() {
        for (String[] t : List.of(new String[]{"lensModelForm", "lenses"}, new String[]{"constructionForm", "models"},
                new String[]{"lensLineForm", "lines"})) {
            DataFormElement grid = element(t[0], t[1]);
            assertFalse(grid.isEditable(), t[0] + "." + t[1]);
            assertTrue(grid.readOnlyGrid(), t[0] + "." + t[1]);
        }
        assertFalse(element("lensModelForm", "versions").readOnlyGrid(), "an editable table");
        assertFalse(element("lensModelForm", "name").readOnlyGrid(), "not a table");
    }

    @Test
    void aRowOfAReadOnlyTableIsNotDeleted() {
        long lens = ((Number) grids.getGridData("lensModelForm", "lenses", 202L, Map.of(), 0, 1)
                .items().get(0).get("id")).longValue();
        String message = assertThrows(IllegalArgumentException.class,
                () -> grids.deleteGridEntity("lensModelForm", "lenses", lens)).getMessage();
        assertEquals("Table 'lenses' of form 'lensModelForm' is read-only", message);
        assertEquals(1, grids.getGridData("lensModelForm", "lenses", 202L, Map.of(), 0, 50).items().stream()
                .filter(r -> ((Number) r.get("id")).longValue() == lens).count());
    }

    @Test
    void noRowIsAddedThroughAReadOnlyTable() {
        PendingChild pending = new PendingChild();
        pending.setDataFormCode("lensForm");
        pending.setSourceElementCode("lenses");
        pending.setValues(new LinkedHashMap<>(Map.of("applicationArea", "CAMERA")));
        DataFormData model = new DataFormData();
        model.setDataFormCode("lensModelForm");
        model.setEntityId(202L);
        model.setValues(new LinkedHashMap<>());
        model.setPendingChildren(List.of(pending));
        assertEquals("Table 'lenses' of form 'lensModelForm' is read-only",
                assertThrows(IllegalArgumentException.class, () -> saveService.save(model)).getMessage());

        DataFormData row = new DataFormData();
        row.setDataFormCode("lensForm");
        row.setValues(new LinkedHashMap<>(Map.of("applicationArea", "CAMERA")));
        row.setParent(new ParentLink("lensModelForm", "lenses", 202L));
        assertEquals("Table 'lenses' of form 'lensModelForm' is read-only",
                assertThrows(IllegalArgumentException.class, () -> saveService.save(row)).getMessage());
    }
}
