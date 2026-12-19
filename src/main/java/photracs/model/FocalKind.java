package photracs.model;

/**
 * How many focal lengths a lens model has (lenses.md L17.8, topic CW51A
 * W8): one ({@code UNIFOCAL}, a prime), a continuous range
 * ({@code VARIOFOCAL}, a zoom), several fixed ones under one entry
 * ({@code RANGE}, e.g. a series 50–360 or a dual lens), or not known
 * ({@code UNKNOWN}). "Focal to" and "aperture to" apply only to
 * VARIOFOCAL and RANGE. Adding a value later means rebuilding the
 * table's CHECK constraint (lenses.md L3.6).
 */
public enum FocalKind {
    UNIFOCAL, VARIOFOCAL, RANGE, UNKNOWN
}
