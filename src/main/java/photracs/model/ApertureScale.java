package photracs.model;

/**
 * Scale of the aperture ring of a version (lenses.md L18.14, decision AN; phase B3, V0051). Another
 * old scale (e.g. the Stolze numbers of Goerz) is RELATIVE_EXPOSURE with its name in the version note.
 */
public enum ApertureScale {
    /** f-numbers. */
    F_NUMBER,
    /** Numbers proportional to the exposure time (old scales). */
    RELATIVE_EXPOSURE
}
