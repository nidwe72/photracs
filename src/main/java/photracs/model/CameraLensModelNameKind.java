package photracs.model;

/**
 * Kind of a further name of a lens model in its name list (lenses.md L18.11,
 * decision ND; phase B7, V0047). The model's own {@code name} is the name the
 * app shows (SF); these are the others.
 */
public enum CameraLensModelNameKind {
    /** As engraved on the lens. */
    ENGRAVED,
    /** As written in a catalogue or price list. */
    CATALOGUE,
    /** Used in one market or country. */
    REGIONAL,
    /** An order or product code, linked to its version (VT, phase B3). */
    CODE,
    /** An earlier name of the model. */
    FORMER
}
