package photracs.model;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.DataForm;
import sciens.cyrodracs.appconfig.DataFormData;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.appconfig.DataFormElementType;
import sciens.cyrodracs.appconfig.ValidityResult;
import sciens.cyrodracs.appconfig.service.DataFormPersistenceService;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;

import java.time.Year;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * The Camera Role form and the role years after V0020 (topic CW51A, phase
 * W9, AU5; lenses.md L17.9). Real rows of the snapshot: camera producer 13
 * is the camera role of company 156 Leitz, from 1886, no end. The data fit
 * of the new year rules is part of {@link YearRulesTest}.
 */
@SpringBootTest
class CameraRoleFormTest {

    private static final long LEITZ_ROLE = 13L;
    private static final String RANGE = "Year must be between 1700 and " + (Year.now().getValue() + 1) + ".";

    @Autowired AppConfigStore store;
    @Autowired DataFormPersistenceService persistence;
    @Autowired DataFormSaveService saveService;

    private DataForm form(String code) {
        return store.getAppConfig().getDataForms().get(code);
    }

    @Test
    void theCameraRolesTableOfTheCompanyOpensTheCameraRoleForm() {
        DataFormElement roles = form("companyForm").getElements().get("cameraRoles");
        assertEquals("cameraRoleForm", roles.getDataFormRef());
        assertEquals("company", roles.getParentReference());

        DataForm role = form("cameraRoleForm");
        assertEquals("Camera Role", role.getLabel());
        assertEquals("CAMERA_PRODUCER", role.getEntity());
        assertEquals(List.of("company", "fromYear", "toYear"), List.copyOf(role.getElements().keySet()));
        DataFormElement company = role.getElements().get("company");
        assertEquals(DataFormElementType.ENTITY_SELECT, company.getType());
        assertTrue(company.isMandatory());
        assertEquals("allCompanies", company.getEntityProviderRef());
        assertEquals("cameraRoleFromYearValid", role.getElements().get("fromYear").getValidityRule().getExpressionRef());
        assertEquals("cameraRoleToYearValid", role.getElements().get("toYear").getValidityRule().getExpressionRef());
        assertTrue(store.getIssues().stream().noneMatch(i -> i.toString().contains("cameraRole")
                || i.toString().contains("cameraProducer")), store.getIssues().toString());
    }

    @Test
    void theCameraProducerFormShowsTheRoleYearsBeforeItsMovedMountTable() {
        Map<String, DataFormElement> e = form("cameraProducer").getElements();
        assertEquals(List.of("company", "foundedYear", "closedYear", "roleFromYear", "roleToYear", "lensMountMappings"),
                List.copyOf(e.keySet()));
        assertEquals("fromYear", e.get("roleFromYear").getDataBinding());
        assertEquals("toYear", e.get("roleToYear").getDataBinding());
        assertEquals(DataFormElementType.YEAR_PICKER, e.get("roleFromYear").getType());
        assertTrue(e.get("roleFromYear").canWrite());
        // the moved table kept its settings (R6-4)
        DataFormElement table = e.get("lensMountMappings");
        assertEquals(DataFormElementType.GRID, table.getType());
        assertEquals("lensMountMappingForm", table.getDataFormRef());
        assertEquals("cameraProducer", table.getParentReference());
        assertEquals("mountsForCurrentProducer", table.getEntityProviderRef());
        assertEquals(3, table.getTableColumns().size());
        assertTrue(table.isEditable());
        // its comment column can now be filled (W0 finding F2)
        assertEquals(List.of("cameraProducer", "cameraLensMount", "comment"),
                List.copyOf(form("lensMountMappingForm").getElements().keySet()));
    }

    private Map<String, String> check(String form, Long id, Object... kv) {
        Map<String, Object> values = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) values.put((String) kv[i], kv[i + 1]);
        DataFormData d = new DataFormData();
        d.setDataFormCode(form);
        d.setEntityId(id);
        d.setValues(values);
        Map<String, String> out = new LinkedHashMap<>();
        for (ValidityResult r : persistence.check(d)) out.put(r.getElement(), r.getMessage());
        return out;
    }

    @Test
    void theRoleYearsHaveTheYearRulesWithTheirLabels() {
        assertEquals(Map.of(), check("cameraRoleForm", LEITZ_ROLE));
        assertEquals(Map.of(), check("cameraProducer", LEITZ_ROLE));
        assertEquals(Map.of("toYear", "Must not be before fromYear."),
                check("cameraRoleForm", LEITZ_ROLE, "fromYear", 1930, "toYear", 1925));
        assertEquals(Map.of("fromYear", RANGE), check("cameraRoleForm", LEITZ_ROLE, "fromYear", 1650));
        assertEquals(Map.of("roleToYear", "Must not be before roleFromYear."),
                check("cameraProducer", LEITZ_ROLE, "roleFromYear", 1930, "roleToYear", 1925));
        assertEquals(Map.of("roleFromYear", RANGE), check("cameraProducer", LEITZ_ROLE, "roleFromYear", 1650));
    }

    @Test
    void saveRefusesAWrongRoleYear() {
        DataFormData d = new DataFormData();
        d.setDataFormCode("cameraRoleForm");
        d.setEntityId(LEITZ_ROLE);
        d.setValues(new LinkedHashMap<>(Map.of("toYear", 1800)));
        String refusal = assertThrows(IllegalArgumentException.class, () -> saveService.save(d)).getMessage();
        assertEquals("Field 'toYear': Must not be before fromYear.", refusal);
    }
}
