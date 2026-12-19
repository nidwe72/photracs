package photracs.model;

/**
 * The kind of record whose source key a {@link SourceKeyHistory} row
 * records (lenses.md L18.32, decision RP; V0039).
 */
public enum SourceKeyRecordType {
    /** {@link CameraLens} */
    LENS,
    /** {@link CameraLensVersion} */
    VERSION,
    /** {@link CameraLensModel} */
    MODEL
}
