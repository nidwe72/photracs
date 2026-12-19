package photracs.model;

/**
 * How a lens attaches to the camera, from standardized to not
 * standardized (lenses.md L3.5, L18.6; source {@code mount.kind} in
 * brackets). Since V0024 (A1a) the mount kind only says how a lens
 * attaches; what a lens is used for is its {@link ApplicationArea}.
 * Empty until the export's mounts file gives it (Visoflex, Ricoh GXR,
 * Mamiya C; decision IK).
 */
public enum CameraLensMountKind {
    /** Bayonet: Nikon F, Canon EF (bajonett). */
    BAYONET,
    /** Standardized thread: M39, M42, T2 (gewinde). */
    THREAD,
    /** Non-standard thread or flange, often no shutter (fassung). */
    BARREL,
    /** Lens cells screwed into a shutter (verschluss). */
    SHUTTER,
    /** An interchangeable front element or attachment lens (Canon EX, Contaflex, Retina; decisions PM, MK, FG). */
    ATTACHMENT,
    /** Built in, not interchangeable (fest). */
    FIXED,
    /** The real mount is not known: the one "Unknown mount" (decisions PM, MK, XU). */
    UNKNOWN,
    /** Interchangeable mount adapter such as Adaptall (adaptersystem). */
    ADAPTER_SYSTEM
}
