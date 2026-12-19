package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectEntity;
import sciens.cyrodracs.appconfig.persistence.AppConfigObjectRepository;
import sciens.cyrodracs.appconfig.persistence.AppConfigTypeRepository;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService;
import sciens.cyrodracs.appconfig.service.AppConfigChangeService.ConfigChangeRejectedException;
import sciens.cyrodracs.appconfig.service.AppConfigMutationService;
import sciens.cyrodracs.appconfig.service.AppConfigTreeBuilder;
import sciens.cyrodracs.appconfig.web.AddNodeRequest;

import java.util.ArrayList;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Bug-fix plan B1: a broken configuration never stops the backend, and a
 * change that would break it is rejected and rolled back.
 */
@SpringBootTest
class ConfigSafetyNetTest {

    @Autowired AppConfigStore store;
    @Autowired AppConfigTreeBuilder treeBuilder;
    @Autowired AppConfigChangeService changes;
    @Autowired AppConfigMutationService mutations;
    @Autowired AppConfigObjectRepository objects;
    @Autowired AppConfigTypeRepository types;
    @Autowired TransactionTemplate tx;

    private final List<Long> createdRoots = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        tx.executeWithoutResult(s -> createdRoots.forEach(id -> {
            if (objects.existsById(id)) mutations.deleteNode(id);
        }));
        createdRoots.clear();
        store.reload();
    }

    private Long rootId() {
        return store.getAppConfig().getId();
    }

    /** Adds a row outside the change service (simulates a broken DB) and returns its id. */
    private Long insertDirectly(Long parentId, String typeCode, String code, String enumValue) {
        return tx.execute(s -> {
            AppConfigObjectEntity row = new AppConfigObjectEntity();
            row.setType(types.findByCode(typeCode).orElseThrow());
            row.setCode(code);
            row.setEnumValue(enumValue);
            row.setParentObject(parentId == null ? null : objects.findById(parentId).orElseThrow());
            return objects.save(row).getId();
        });
    }

    private Long childId(Long parentId, String code) {
        return tx.execute(s -> objects.findByParentObject(objects.findById(parentId).orElseThrow()).stream()
                .filter(o -> code.equals(o.getCode())).map(AppConfigObjectEntity::getId)
                .reduce((a, b) -> b).orElseThrow());
    }

    @Test
    void unknownEnumValueAndBrokenReferenceAreSkippedAndReported() {
        Long view = insertDirectly(rootId(), "ViewNode", "safetyNetView", null);
        createdRoots.add(view);
        insertDirectly(view, "ViewNodeType", "safetyNetView_type", "NO_SUCH_TYPE");
        Long form = insertDirectly(rootId(), "DataForm", "safetyNetForm", null);
        createdRoots.add(form);
        Long element = insertDirectly(form, "DataFormElement", "a", null);
        insertDirectly(element, "ReloadOnChangeOf", "missingElement", null);

        AppConfigTreeBuilder.BuildResult result = treeBuilder.build();

        assertNotNull(result.config(), "the configuration still loads");
        assertNotNull(result.config().getViewTree().get("safetyNetView"));
        assertNull(result.config().getViewTree().get("safetyNetView").getType());
        assertTrue(result.config().getDataForms().get("safetyNetForm")
                .getElements().get("a").getReloadOnChangeOf().isEmpty());
        List<String> codes = result.issues().stream().map(ConfigIssue::code).toList();
        assertTrue(codes.contains("UNKNOWN_ENUM_VALUE"), codes.toString());
        assertTrue(codes.contains("BROKEN_RELOAD_ON_CHANGE_OF"), codes.toString());
    }

    @Test
    void changeIntroducingAProblemIsRejectedAndNothingIsWritten() {
        long rowsBefore = objects.count();
        String versionBefore = store.getVersion();

        // Two views with the same code: a new DUPLICATE_CODE problem.
        ConfigChangeRejectedException e = assertThrows(ConfigChangeRejectedException.class,
                () -> changes.apply(() -> {
                    mutations.addNode(new AddNodeRequest(rootId(), "ViewNode", "safetyNetDup", null));
                    mutations.addNode(new AddNodeRequest(rootId(), "ViewNode", "safetyNetDup", null));
                }));
        assertTrue(e.getIssues().stream().anyMatch(i -> i.code().equals("DUPLICATE_CODE")), e.getMessage());
        assertEquals(rowsBefore, objects.count(), "rolled back");
        assertEquals(versionBefore, store.getVersion(), "live configuration unchanged");
    }

    @Test
    void validChangeIsSwappedInAfterCommitWithNewVersion() {
        String versionBefore = store.getVersion();
        changes.apply(() -> mutations.addNode(new AddNodeRequest(rootId(), "ViewNode", "safetyNetValid", null)));
        createdRoots.add(childId(rootId(), "safetyNetValid"));

        assertNotNull(store.getAppConfig().getViewTree().get("safetyNetValid"));
        assertNotEquals(versionBefore, store.getVersion());
        assertTrue(store.getVersion().matches("[0-9a-f]{8}:\\d+"), store.getVersion());
        assertEquals(store.getVersion(), store.getAppConfig().getVersion());
    }

    @Test
    void oldProblemsDoNotBlockAChange() {
        Long broken = insertDirectly(rootId(), "ViewNode", "safetyNetOld", null);
        createdRoots.add(broken);
        insertDirectly(broken, "ViewNodeType", "safetyNetOld_type", "NO_SUCH_TYPE");
        store.reload();
        assertFalse(store.getIssues().isEmpty());

        changes.apply(() -> mutations.addNode(new AddNodeRequest(rootId(), "ViewNode", "safetyNetNew", null)));
        createdRoots.add(childId(rootId(), "safetyNetNew"));

        assertNotNull(store.getAppConfig().getViewTree().get("safetyNetNew"));
    }

    @Test
    void deletingAnElementRemovesReloadOnChangeOfEntriesNamingIt() {
        // The repro of the bug list: deleting an element named in another
        // element's reloadOnChangeOf made the next backend start fail.
        changes.apply(() -> mutations.addNode(new AddNodeRequest(rootId(), "DataForm", "safetyNetCascade", null)));
        Long form = childId(rootId(), "safetyNetCascade");
        createdRoots.add(form);
        changes.apply(() -> {
            mutations.addNode(new AddNodeRequest(form, "DataFormElement", "producer", null));
            mutations.addNode(new AddNodeRequest(form, "DataFormElement", "mount", null));
        });
        Long mount = childId(form, "mount");
        changes.apply(() -> mutations.addNode(new AddNodeRequest(mount, "ReloadOnChangeOf", "producer", null)));
        Long producer = childId(form, "producer");

        changes.apply(() -> mutations.deleteNode(producer));

        DataForm built = store.getAppConfig().getDataForms().get("safetyNetCascade");
        assertNull(built.getElements().get("producer"));
        assertTrue(built.getElements().get("mount").getReloadOnChangeOf().isEmpty());
        assertTrue(store.getIssues().stream().noneMatch(i -> "WARNING".equals(i.severity()) && i.message().contains("safetyNetCascade")),
                store.getIssues().toString());
    }

    @Test
    void elementsAreBuiltInTheOrderOfCreation() {
        List<String> elements = new ArrayList<>(store.getAppConfig().getDataForms().get("camera")
                .getElements().keySet());
        assertEquals(List.of("name", "cameraProducer", "cameraLensMount2CameraProducer", "releaseYear"), elements);
    }
}
