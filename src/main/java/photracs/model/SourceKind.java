package photracs.model;

/**
 * Kind of a {@link Source} (lenses.md L18.13, decision SK; V0039). There is
 * no kind PATENT: a source claim can point to a patent instead (later, B12).
 */
public enum SourceKind {
    BOOK,
    ALMANAC,
    CATALOGUE,
    DEALER,
    EXHIBITION,
    WEBSITE,
    DATABASE,
    OWN_OBSERVATION
}
