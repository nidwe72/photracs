package photracs.guards;

import org.junit.jupiter.api.Test;
import sciens.cyrodracs.testsupport.Workspace;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.regex.Pattern;
import java.util.stream.Stream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * photracs' package boundary (playground phase D10, model v5 D10): the app's
 * code and tests live in {@code photracs…} only. The framework's package
 * {@code sciens.cyrodracs} belongs to {@code ../cyrodracs}; its Spring tests
 * run in the demo {@code cyrodracs_demo} since phase D7e. A plain file check,
 * no Spring context.
 */
class PackageBoundaryTest {

    private static final Pattern PACKAGE = Pattern.compile("(?m)^\\s*package\\s+([\\w.]+)\\s*;");

    @Test
    void everySourceFileIsInAPhotracsPackage() throws IOException {
        for (String root : List.of("photracs/src/main/java", "photracs/src/test/java")) {
            Path dir = Workspace.resolve(root);
            assertTrue(Files.isDirectory(dir), root + " missing");
            assertTrue(Files.notExists(dir.resolve("sciens")), root + "/sciens must not exist");
            List<String> outside;
            try (Stream<Path> files = Files.walk(dir)) {
                outside = files.filter(p -> p.toString().endsWith(".java"))
                        .filter(p -> !isPhotracsPackage(p))
                        .map(p -> dir.relativize(p).toString())
                        .sorted()
                        .toList();
            }
            assertEquals(List.of(), outside, "source files outside photracs… in " + root);
        }
    }

    private static boolean isPhotracsPackage(Path file) {
        try {
            var m = PACKAGE.matcher(Files.readString(file));
            if (!m.find()) {
                return false;
            }
            String pkg = m.group(1);
            return pkg.equals("photracs") || pkg.startsWith("photracs.");
        } catch (IOException e) {
            throw new IllegalStateException(file.toString(), e);
        }
    }
}
