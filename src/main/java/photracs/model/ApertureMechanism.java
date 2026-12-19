package photracs.model;

/**
 * How the aperture of a lens is set (lenses.md L18.14, L18.33 decision RL; phase B3, V0051).
 * One value per text of the export; UNKNOWN when the source says nothing.
 */
public enum ApertureMechanism {
    /** A manual aperture ring. */
    MANUAL,
    /** No aperture ring: set by the camera. */
    CAMERA_CONTROLLED,
    /** A preset ring. */
    PRESET,
    /** Automatic diaphragm (stopped down by the camera on release). */
    AUTOMATIC,
    /** Rotating disc stops. */
    ROTATING_DISC,
    /** Electromagnetic diaphragm. */
    ELECTROMAGNETIC,
    /** Waterhouse stops. */
    WATERHOUSE,
    /** The iris sits in the shutter. */
    IN_SHUTTER,
    /** Not known. */
    UNKNOWN
}
