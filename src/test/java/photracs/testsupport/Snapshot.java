package photracs.testsupport;

import sciens.cyrodracs.testsupport.Workspace;

/**
 * The UI-test snapshot of photracs, {@code photracs_tests_ui/snapshot} in the
 * workspace: the source of the test database (surefire property
 * {@code test.db.source} in {@code pom.xml}) and the read-only reference of
 * the snapshot tests. App-side since playground phase D3: the framework's
 * generic {@code TestDatabaseSession} (artifact {@code cyrodracs-test-support})
 * knows no application's files.
 */
public final class Snapshot {

    private Snapshot() {
    }

    /** A file of the snapshot folder, found in the workspace by {@link Workspace}. */
    public static String file(String name) {
        return Workspace.resolve("photracs_tests_ui/snapshot").resolve(name).toString();
    }
}
