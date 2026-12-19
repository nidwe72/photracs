package photracs.model;

/**
 * Kind of a filter system (lenses.md L18.14, L18.33 decision RL; phase B3, V0051).
 */
public enum FilterSystemKind {
    /** Screw-in filter thread, size in mm. */
    SCREW_IN,
    /** Drop-in filter (in a slot of the lens). */
    DROP_IN,
    /** Rear filter (behind the last element). */
    REAR,
    /** Slip-on filter, size in mm. */
    SLIP_ON,
    /** Large front filter, e.g. 112 mm. */
    FRONT,
    /** Series adapter filter; the size is the Series number. */
    SERIES,
    /** Built-in filters (turret). */
    BUILT_IN
}
