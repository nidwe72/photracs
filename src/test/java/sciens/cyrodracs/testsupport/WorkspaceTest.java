package sciens.cyrodracs.testsupport;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** The workspace locator (separation phase S4c0). */
class WorkspaceTest {

    @Test
    void walksUpToTheFolderHoldingCyrodracsDb(@TempDir Path tmp) throws Exception {
        Files.createDirectories(tmp.resolve("cyrodracs_db"));
        Path deep = Files.createDirectories(tmp.resolve("cyrodracs/photracs/sub"));
        assertEquals(tmp, Workspace.root(null, deep));
        assertEquals(tmp, Workspace.root(" ", tmp));
    }

    @Test
    void environmentVariableWins(@TempDir Path tmp) {
        assertEquals(tmp.resolve("ws"), Workspace.root(tmp.resolve("ws").toString(), Path.of("/")));
    }

    @Test
    void noWorkspaceIsAClearError(@TempDir Path tmp) {
        IllegalStateException e = assertThrows(IllegalStateException.class, () -> Workspace.root(null, tmp));
        assertTrue(e.getMessage().contains("CYRODRACS_WORKSPACE"), e.getMessage());
    }

    @Test
    void thisRunFindsTheSiblingRepos() {
        assertTrue(Files.isDirectory(Workspace.resolve("cyrodracs")));
        assertTrue(Files.isRegularFile(Workspace.resolve("photracs_tests_ui/snapshot/photracs.db")));
    }
}
