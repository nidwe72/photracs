package photracs.model;

/**
 * The one certainty list of the app (lenses.md L18.12; decisions DC, MC):
 * how sure the sources are about a value. It replaces the lens's former
 * {@code MountCertainty} (CERTAIN, PARTLY, UNCLEAR; V0026). Every field of
 * this type is required, default UNKNOWN (ND2).
 */
public enum Certainty {
    /** Confirmed (formerly CERTAIN). */
    SURE,
    /** Likely (formerly PARTLY). */
    PROBABLE,
    /** An estimate (formerly UNCLEAR). */
    GUESSED,
    /** Nothing known, e.g. a lens on the "Unknown mount". */
    UNKNOWN
}
