package photracs.model;

/**
 * Kind of a dated note on a lens (lenses.md L18.5, decision VA; phase B3, V0051).
 */
public enum CameraLensNoteKind {
    /** A change of the coating. */
    COATING,
    /** A finish, e.g. black or chrome. */
    FINISH,
    /** A special edition. */
    EDITION
}
