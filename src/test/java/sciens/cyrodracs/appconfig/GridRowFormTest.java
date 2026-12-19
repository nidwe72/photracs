package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService;
import sciens.cyrodracs.appconfig.service.AppConfigMutationService;
import sciens.cyrodracs.appconfig.service.GridDataService;
import sciens.cyrodracs.appconfig.web.ChildValue;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * A table names the form of its rows (`gridElement.md` G9.6; framework
 * phase G9c1): {@code dataFormRef}, {@code allowAdd}, and the form's
 * {@code label}. Test table e2eFormRows of e2eParentForm (test-config.sql)
 * has no provider: its rows come from its form's entity.
 */
@SpringBootTest
class GridRowFormTest {

    @Autowired GridDataService grids;
    @Autowired AppConfigStore store;
    @Autowired AppConfigChangeService changes;
    @Autowired AppConfigMutationService mutations;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
        store.reload();
    }

    private void set(long elementId, String type, String value, String previous) {
        changes.apply(() -> mutations.setChildValues(elementId, null, List.of(new ChildValue(type, value, null))));
        undo.add(() -> changes.apply(() -> mutations.setChildValues(elementId, null,
                List.of(new ChildValue(type, previous, null)))));
    }

    private boolean hasIssue(String code) {
        return store.getIssues().stream().anyMatch(i -> i.code().equals(code));
    }

    @Test
    void settingsAreRead() {
        DataFormElement rows = store.getAppConfig().getDataForms().get("e2eParentForm").getElements().get("e2eFormRows");
        assertEquals("e2eMappingForm", rows.getDataFormRef());
        assertFalse(rows.isAllowAdd());
        assertNull(rows.getEntityProviderRef());
        DataFormElement mounts = store.getAppConfig().getDataForms().get("e2eParentForm").getElements().get("e2eMounts");
        assertTrue(mounts.isAllowAdd(), "no row: \"+\" is shown");
        assertEquals("Mount mapping", store.getAppConfig().getDataForms().get("e2eMappingForm").getLabel());
        assertNull(store.getAppConfig().getDataForms().get("e2eParentForm").getLabel());
    }

    @Test
    void theConvertedAppTableNamesItsForm() {
        DataFormElement grid = store.getAppConfig().getDataForms().get("cameraProducer").getElements().get("lensMountMappings");
        assertEquals("lensMountMappingForm", grid.getDataFormRef());
        assertEquals("LensMount Assignment", store.getAppConfig().getDataForms().get("lensMountMappingForm").getLabel());
    }

    @Test
    void aTableWithoutProviderShowsTheRowsOfItsFormsEntitySortedById() {
        GridDataService.GridPagedResult result = grids.getGridData("e2eParentForm", "e2eFormRows", 7L, Map.of(), 0, 50);
        assertEquals(List.of(2L, 5L), result.items().stream().map(r -> r.get("id")).toList());
        assertEquals(2, result.totalCount());
    }

    @Test
    void theTestConfigurationHasNoRowFormFindings() {
        assertFalse(hasIssue("GRID_WITHOUT_ROWS"), store.getIssues().toString());
        assertFalse(hasIssue("GRID_FORM_TYPE_MISMATCH"), store.getIssues().toString());
    }

    @Test
    void aProviderOfAnotherTypeThanTheRowFormIsAWarning() {
        set(100340L, "EntityProviderRef", "cameras", null);
        assertTrue(hasIssue("GRID_FORM_TYPE_MISMATCH"));
    }

    @Test
    void aTableWithNeitherProviderNorFormIsAWarning() {
        set(100340L, "GridDataFormRef", null, "e2eMappingForm");
        assertTrue(hasIssue("GRID_WITHOUT_ROWS"));
    }
}
