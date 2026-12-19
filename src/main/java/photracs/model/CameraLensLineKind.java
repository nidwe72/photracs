package photracs.model;

/**
 * Kind of a lens line (lenses.md L18.11; decision ML): a product series, a lens system (a line spanning
 * mounts or couplings, e.g. Contaflex), or a group that is the parent of other lines (e.g. "F Autofokus").
 */
public enum CameraLensLineKind {
    SERIES,
    SYSTEM,
    GROUP
}
