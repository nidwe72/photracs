package photracs.model;

/**
 * What a lens is used for (lenses.md L18.6; decisions AA, EA, ND2): set on
 * the lens, not on its model or mount, so one model can have a camera and
 * an enlarger lens on the same mount. Required, default CAMERA.
 */
public enum ApplicationArea {
    /** Taking lens of a still camera. */
    CAMERA,
    /** Enlarger lens. */
    ENLARGER,
    /** Cine (small gauge) lens. */
    CINE,
    /** Projection or lantern lens. */
    PROJECTION
}
