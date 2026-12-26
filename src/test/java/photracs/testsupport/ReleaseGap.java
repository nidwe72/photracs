package photracs.testsupport;

import sciens.cyrodracs.migration.MigrationLedger;
import sciens.cyrodracs.testsupport.Workspace;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Collection;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The release gap of the framework's V scripts (coordination G4 A, T0 WG4):
 * the V scripts photracs sees (with the private switch: the working copy of
 * {@code ../cyrodracs}) that the framework release named in
 * {@code photracs/pom.xml} ({@code cyrodracs.version}) does not hold yet.
 * Such a script is not applied to the dev DB and the snapshot before that
 * release (it reaches them in the release phase, after a backup), so the
 * guards about pending scripts treat it as a known gap until then: they
 * abort (skipped, with the reason) when every pending script is in the gap,
 * and fail as before for anything else.
 *
 * <p>Without the switch (the release check, on the released jar) the gap is
 * empty. Without git, the tag or the workspace repo the gap is empty too, so
 * the guards stay strict.
 */
public final class ReleaseGap {

    private static final Pattern VERSION = Pattern.compile("\\b([VA]\\d{4})__");
    private static final String V_FOLDER = "framework/src/main/resources/db/migrations";
    private static Set<String> gap;

    private ReleaseGap() {
    }

    /** The framework tag photracs names, e.g. {@code v0.5.0}; null if not found. */
    public static String releasedTag() {
        try {
            String pom = Files.readString(Workspace.resolve("photracs/pom.xml"), StandardCharsets.UTF_8);
            Matcher m = Pattern.compile("<cyrodracs.version>\\s*([^<\\s]+)\\s*</cyrodracs.version>").matcher(pom);
            return m.find() ? m.group(1) : null;
        } catch (Exception e) {
            return null;
        }
    }

    /** Versions (e.g. {@code V0068}) of the V scripts seen here but not in the released framework. */
    public static synchronized Set<String> versions() {
        if (gap != null) {
            return gap;
        }
        Set<String> out = new TreeSet<>();
        String tag = releasedTag();
        Set<String> released = tag == null ? null : releasedFiles(tag);
        if (released != null) {
            for (MigrationLedger.Script s : MigrationLedger.scripts().values()) {
                if (s.version().startsWith("V") && released.stream().noneMatch(f -> f.startsWith(s.file() + "."))) {
                    out.add(s.version());
                }
            }
        }
        gap = Set.copyOf(out);
        return gap;
    }

    /**
     * The versions named in {@code lines} (script file names like
     * {@code V0068__display_tone_type}), if there is at least one and every one
     * is in the gap; otherwise an empty set (the caller then fails as before).
     */
    public static Set<String> onlyGap(Collection<String> lines) {
        Set<String> named = new TreeSet<>();
        for (String l : lines) {
            Matcher m = VERSION.matcher(l);
            if (!m.find()) {
                return Set.of();
            }
            named.add(m.group(1));
        }
        return !named.isEmpty() && versions().containsAll(named) ? named : Set.of();
    }

    /** The reason text of a skipped guard. */
    public static String reason(Set<String> versions) {
        return versions + " newer than the framework release " + releasedTag()
                + " that photracs names: pending until the release applies it (coordination G4 A)";
    }

    private static Set<String> releasedFiles(String tag) {
        try {
            Path repo = Workspace.resolve("cyrodracs");
            Process p = new ProcessBuilder("git", "-C", repo.toString(), "ls-tree", "--name-only",
                    tag + ":" + V_FOLDER).redirectErrorStream(true).start();
            String out = new String(p.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
            if (!p.waitFor(30, TimeUnit.SECONDS) || p.exitValue() != 0) {
                return null;
            }
            return new TreeSet<>(out.strip().lines().toList());
        } catch (Exception e) {
            return null;
        }
    }
}
