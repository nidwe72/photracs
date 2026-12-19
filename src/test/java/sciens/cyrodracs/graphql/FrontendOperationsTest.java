package sciens.cyrodracs.graphql;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Stream;

import org.junit.jupiter.api.Test;
import sciens.cyrodracs.testsupport.Workspace;

import graphql.language.Document;
import graphql.parser.Parser;
import graphql.schema.GraphQLSchema;
import graphql.schema.idl.SchemaParser;
import graphql.schema.idl.UnExecutableSchemaGenerator;
import graphql.validation.ValidationError;
import graphql.validation.Validator;

/**
 * Contract between the web app and the backend (separation phase S3b,
 * review 6b F2a): every GraphQL document the frontend sends is valid against
 * the schema this backend generates. If a document names a field the schema
 * lacks, GraphQL rejects the whole request, and the frontend's widget tests
 * cannot see that (their fake link answers any operation).
 *
 * <p>Reads {@code cyrodracs_frontend/lib/**}{@code /*.dart} (the library) and
 * {@code photracs_frontend/lib/**}{@code /*.dart} (the app, repo split E5a)
 * from the workspace ({@link Workspace}: environment variable {@code CYRODRACS_WORKSPACE},
 * else the first folder above the working directory that holds
 * {@code cyrodracs_db/}; guide {@code dev/howtos.md}, "Find the workspace from
 * a script or test").
 * A missing frontend repo fails the test. It checks the library's working
 * copy (HEAD), not the release tag the app names in its pubspec. Documents are the Dart string literals
 * (outside comments) that start with {@code query}, {@code mutation},
 * {@code subscription} or a selection set; the fragment constant
 * {@code _appConfigFields} is appended to every document that spreads
 * {@code ...AppConfigFields}, and its interpolation {@code $_appConfigFields}
 * is replaced by it. Any other interpolation in a document fails the test,
 * because the document could not be checked. No Spring context.
 */
class FrontendOperationsTest {

    /**
     * Number of documents in the frontend, counted when S3b started
     * (2026-12-19). Adding or removing a document means changing this number:
     * that way a document the extraction misses cannot go unnoticed.
     */
    private static final int EXPECTED_DOCUMENTS = 33;

    private static final Pattern DOCUMENT_START =
            Pattern.compile("^(query|mutation|subscription)\\b|^\\{\\s*[A-Za-z_]");
    private static final Pattern INTERPOLATION = Pattern.compile("\\$(\\{|[A-Za-z_])");
    private static final Pattern FRAGMENT_CONSTANT =
            Pattern.compile("const\\s+_appConfigFields\\s*=\\s*");

    /** A string literal of a Dart file, with its position. */
    record Literal(Path file, int line, boolean raw, String body) {
        String where() {
            return file.getFileName() + ":" + line;
        }
    }

    @Test
    void everyFrontendDocumentIsValidAgainstTheSchema() throws IOException {
        List<Path> libs = frontendLibs();
        List<Literal> literals = new ArrayList<>();
        String fragments = null;
        for (Path lib : libs) {
            try (Stream<Path> files = Files.walk(lib)) {
                for (Path file : files.filter(p -> p.toString().endsWith(".dart")).sorted().toList()) {
                    String source = Files.readString(file);
                    List<Literal> found = literals(file, source);
                    Matcher m = FRAGMENT_CONSTANT.matcher(source);
                    if (m.find()) {
                        int offset = m.end();
                        fragments = found.stream()
                                .filter(l -> l.line() == lineOf(source, offset))
                                .map(Literal::body).findFirst().orElse(null);
                    }
                    literals.addAll(found);
                }
            }
        }
        assertNotNull(fragments, "Fragment constant _appConfigFields not found in " + libs);

        GraphQLSchema schema = schema();
        Validator validator = new Validator();
        List<String> problems = new ArrayList<>();
        int documents = 0;
        for (Literal literal : literals) {
            String text = literal.body().strip();
            if (!DOCUMENT_START.matcher(text).find()) {
                continue;
            }
            documents++;
            if (!literal.raw()) {
                text = text.replace("$_appConfigFields", "");
                if (INTERPOLATION.matcher(text).find()) {
                    problems.add(literal.where() + ": document with a Dart interpolation, cannot be checked");
                    continue;
                }
            }
            if (text.contains("...AppConfigFields")) {
                text = text + "\n" + fragments;
            }
            Document document;
            try {
                document = Parser.parse(text);
            } catch (RuntimeException e) {
                problems.add(literal.where() + ": does not parse: " + e.getMessage());
                continue;
            }
            List<ValidationError> errors = validator.validateDocument(schema, document, Locale.ENGLISH);
            for (ValidationError error : errors) {
                problems.add(literal.where() + ": " + error.getMessage());
            }
        }
        assertTrue(problems.isEmpty(), "Frontend GraphQL documents that do not fit the schema:\n  "
                + String.join("\n  ", problems));
        assertEquals(EXPECTED_DOCUMENTS, documents, "Number of GraphQL documents in " + libs
                + " changed: check that each new one was found, then set EXPECTED_DOCUMENTS");
    }

    /** The schema exactly as the backend serves it (same SDL as SchemaSnapshotTest). */
    private static GraphQLSchema schema() {
        GraphQLSchemaConfig config = new GraphQLSchemaConfig();
        String sdl = config.graphqlSchemaSDL(config.javaSchemaGenerator());
        return UnExecutableSchemaGenerator.makeUnExecutableSchema(new SchemaParser().parse(sdl));
    }

    /**
     * {@code cyrodracs_frontend/lib} and {@code photracs_frontend/lib} of the
     * workspace ({@link Workspace}); fails when one is missing.
     */
    private static List<Path> frontendLibs() {
        List<Path> libs = new ArrayList<>();
        for (String repo : List.of("cyrodracs_frontend", "photracs_frontend")) {
            Path lib = Workspace.resolve(repo + "/lib");
            assertTrue(Files.isDirectory(lib), "Frontend missing: " + lib
                    + " (the contract test needs the sibling repo " + repo + ")");
            libs.add(lib);
        }
        return libs;
    }

    private static int lineOf(String source, int offset) {
        int line = 1;
        for (int i = 0; i < offset && i < source.length(); i++) {
            if (source.charAt(i) == '\n') {
                line++;
            }
        }
        return line;
    }

    /**
     * The string literals of a Dart source outside comments: raw
     * ({@code r'…'}) or not, single or triple quotes. Adjacent literals are
     * not joined; interpolations {@code ${…}} are kept as text.
     */
    static List<Literal> literals(Path file, String s) {
        List<Literal> out = new ArrayList<>();
        int n = s.length();
        int i = 0;
        while (i < n) {
            char c = s.charAt(i);
            if (s.startsWith("//", i)) {
                int j = s.indexOf('\n', i);
                i = j < 0 ? n : j;
                continue;
            }
            if (s.startsWith("/*", i)) {
                int j = s.indexOf("*/", i + 2);
                i = j < 0 ? n : j + 2;
                continue;
            }
            boolean raw = false;
            if (c == 'r' && i + 1 < n && (s.charAt(i + 1) == '\'' || s.charAt(i + 1) == '"')
                    && (i == 0 || !(Character.isLetterOrDigit(s.charAt(i - 1)) || s.charAt(i - 1) == '_'))) {
                raw = true;
                i++;
                c = s.charAt(i);
            }
            if (c != '\'' && c != '"') {
                i++;
                continue;
            }
            String quote = s.startsWith("'''", i) || s.startsWith("\"\"\"", i) ? s.substring(i, i + 3) : String.valueOf(c);
            int start = i;
            i += quote.length();
            StringBuilder body = new StringBuilder();
            while (i < n && !s.startsWith(quote, i)) {
                char d = s.charAt(i);
                if (!raw && d == '\\' && i + 1 < n) {
                    body.append(d).append(s.charAt(i + 1));
                    i += 2;
                } else if (!raw && s.startsWith("${", i)) {
                    int depth = 0;
                    while (i < n) {
                        char e = s.charAt(i);
                        body.append(e);
                        i++;
                        if (e == '{') {
                            depth++;
                        } else if (e == '}' && --depth == 0) {
                            break;
                        }
                    }
                } else {
                    if (quote.length() == 1 && d == '\n') {
                        fail(file + ":" + lineOf(s, start) + ": unterminated string literal");
                    }
                    body.append(d);
                    i++;
                }
            }
            i += quote.length();
            out.add(new Literal(file, lineOf(s, start), raw, body.toString()));
        }
        assertFalse(i < n, "Scan stopped early in " + file);
        return out;
    }
}
