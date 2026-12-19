package photracs.model;

/**
 * Kind of a relation between two lens models, or from a model to only a
 * company (lenses.md L18.11; decisions SG, WM, MV; phase B7, V0047).
 */
public enum CameraLensModelRelationKind {
    /** Built under licence of the original. */
    LICENSED,
    /** A copy made without a licence. */
    UNLICENSED_COPY,
    /** The same lens sold under another brand. */
    BRAND_ONLY,
    /** The design was taken over from the original's maker. */
    TAKEN_OVER,
    /** Related, but how is not known. */
    UNCLEAR,
    /** Follows the earlier model of the same line with a new optical design (MV). */
    SUCCESSOR
}
