package photracs.model;

import jakarta.persistence.*;

/**
 * One lens per mount: what was sold and what someone owns (lenses.md
 * L3.7). The lens key (V0032, decisions VK, KF, UA, KN): at most one lens
 * per version, mount, generation, focal and application area. The database
 * index {@code uk_camera_lens_key} uses the generated column
 * {@code focal_key = ifnull(focal_min,-1)} (decision FK2, not mapped here), so
 * an empty focal counts as one value; the constraint below names
 * {@code focal_min}, so the form save checks the key only when the focal is
 * filled and otherwise the database refuses the duplicate.
 */
@Entity
@Table(name = "CAMERA_LENS",
        indexes = {
                @Index(name = "idx_camera_lens_mount", columnList = "mount_id"),
                @Index(name = "idx_camera_lens_version", columnList = "version_id"),
                @Index(name = "idx_camera_lens_generation", columnList = "generation_id")},
        uniqueConstraints = @UniqueConstraint(name = "uk_camera_lens_key",
                columnNames = {"version_id", "mount_id", "generation_id", "focal_min", "application_area"}))
public class CameraLens {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /** Empty only on a record made in the UI; the stored lenses with an unknown mount are on "Unknown mount" (V0024). */
    @ManyToOne
    @JoinColumn(name = "mount_id")
    private CameraLensMount mount;

    /**
     * The version this lens belongs to (V0030), and through it the model:
     * the lens's own model link was dropped in A3c-2 (V0035, decision LV),
     * paths read {@code version.model.*}. Required (A3a-2, V0031, decision
     * IB); a new lens is added in its version's lens table (decision VS).
     */
    @ManyToOne(optional = false)
    @JoinColumn(name = "version_id", nullable = false)
    private CameraLensVersion version;

    /** Coupling generation of the mount (V0030, KN: "unknown" when not known); required since A3a-2 (V0031, IB). */
    @ManyToOne(optional = false)
    @JoinColumn(name = "generation_id", nullable = false)
    private CameraLensMountGeneration generation;

    /** Optional addition to the computed name (decision VA); a lens has no name of its own. */
    @Column(name = "name_addition")
    private String nameAddition;

    /*
     * Dating (decision MDT): the same eight fields as on the model and the
     * version, the years of the lens on its mount (VF, YL). They replace the
     * always empty from_year / to_year (V0043, lens model update B1, IB);
     * empty until the export's lens rows bring them (B3, UL).
     */

    @Column(name = "from_earliest")
    private Integer fromEarliest;

    @Column(name = "from_latest")
    private Integer fromLatest;

    /** Required, false by default. */
    @Column(name = "from_circa", nullable = false)
    private Boolean fromCirca = false;

    @Column(name = "to_earliest")
    private Integer toEarliest;

    @Column(name = "to_latest")
    private Integer toLatest;

    /** Required, false by default. */
    @Column(name = "to_ongoing", nullable = false)
    private Boolean toOngoing = false;

    /** Required, UNKNOWN by default (ND2). */
    @Enumerated(EnumType.STRING)
    @Column(name = "dating_certainty", nullable = false)
    private Certainty datingCertainty = Certainty.UNKNOWN;

    @Column(name = "dating_reason")
    private String datingReason;

    /** How sure the sources are about the lens on this mount; required, UNKNOWN by default (V0026, ND2). */
    @Enumerated(EnumType.STRING)
    @Column(name = "mount_certainty", nullable = false)
    private Certainty mountCertainty = Certainty.UNKNOWN;

    /** What the lens is used for; required, CAMERA by default (ND2). */
    @Enumerated(EnumType.STRING)
    @Column(name = "application_area", nullable = false)
    private ApplicationArea applicationArea = ApplicationArea.CAMERA;

    /**
     * One, a range or several focal lengths (decisions KF, FK; V0032, copied
     * from the model). Edited on the lens form since A3b-2 (V0033: the
     * V0019 block, rules lensHasFocalRange, lensFocalFromValid ...); the
     * model's focal fields were dropped in A3c-1 (V0034). NOT NULL in the
     * database since V0038 (review finding F2).
     */
    @Enumerated(EnumType.STRING)
    @Column(name = "focal_kind", nullable = false)
    private FocalKind focalKind;

    /** Focal length, or the first one (mm; a factor for converters); part of the lens key. */
    @Column(name = "focal_min")
    private Double focalMin;

    /** Last focal length: only for VARIOFOCAL and RANGE. */
    @Column(name = "focal_max")
    private Double focalMax;

    /** Largest aperture at the short end, or the only one (decision AN; the model's aperture_min). */
    @Column(name = "largest_aperture_wide")
    private Double largestApertureWide;

    /** Largest aperture at the long end: only for VARIOFOCAL and RANGE (AN; the model's aperture_max). */
    @Column(name = "largest_aperture_tele")
    private Double largestApertureTele;

    /** {@code lens:<lens id>@<mount id>}, or {@code @none} without mount (L16). */
    @Column(name = "source_key")
    private String sourceKey;

    /*
     * Lens facts (lenses.md L18.14, decisions VF, RL; phase B3, V0051).
     */

    /** Required, UNKNOWN by default (RL). */
    @Enumerated(EnumType.STRING)
    @Column(name = "aperture_mechanism", nullable = false)
    private ApertureMechanism apertureMechanism = ApertureMechanism.UNKNOWN;

    @ManyToOne
    @JoinColumn(name = "focus_drive_id")
    private FocusDrive focusDrive;

    /** Empty = not known. */
    @Column(name = "stabilised")
    private Boolean stabilised;

    /** Required, false by default. */
    @Column(name = "often_sold_as_kit", nullable = false)
    private Boolean oftenSoldAsKit = false;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensMount getMount() { return mount; }
    public void setMount(CameraLensMount mount) { this.mount = mount; }

    public CameraLensVersion getVersion() { return version; }
    public void setVersion(CameraLensVersion version) { this.version = version; }

    public CameraLensMountGeneration getGeneration() { return generation; }
    public void setGeneration(CameraLensMountGeneration generation) { this.generation = generation; }

    public String getNameAddition() { return nameAddition; }
    public void setNameAddition(String nameAddition) { this.nameAddition = nameAddition; }

    public Integer getFromEarliest() { return fromEarliest; }
    public void setFromEarliest(Integer fromEarliest) { this.fromEarliest = fromEarliest; }

    public Integer getFromLatest() { return fromLatest; }
    public void setFromLatest(Integer fromLatest) { this.fromLatest = fromLatest; }

    public Boolean getFromCirca() { return fromCirca; }
    public void setFromCirca(Boolean fromCirca) { this.fromCirca = fromCirca; }

    public Integer getToEarliest() { return toEarliest; }
    public void setToEarliest(Integer toEarliest) { this.toEarliest = toEarliest; }

    public Integer getToLatest() { return toLatest; }
    public void setToLatest(Integer toLatest) { this.toLatest = toLatest; }

    public Boolean getToOngoing() { return toOngoing; }
    public void setToOngoing(Boolean toOngoing) { this.toOngoing = toOngoing; }

    public Certainty getDatingCertainty() { return datingCertainty; }
    public void setDatingCertainty(Certainty datingCertainty) { this.datingCertainty = datingCertainty; }

    public String getDatingReason() { return datingReason; }
    public void setDatingReason(String datingReason) { this.datingReason = datingReason; }

    public Certainty getMountCertainty() { return mountCertainty; }
    public void setMountCertainty(Certainty mountCertainty) { this.mountCertainty = mountCertainty; }

    public ApplicationArea getApplicationArea() { return applicationArea; }
    public void setApplicationArea(ApplicationArea applicationArea) { this.applicationArea = applicationArea; }

    public FocalKind getFocalKind() { return focalKind; }
    public void setFocalKind(FocalKind focalKind) { this.focalKind = focalKind; }

    public Double getFocalMin() { return focalMin; }
    public void setFocalMin(Double focalMin) { this.focalMin = focalMin; }

    public Double getFocalMax() { return focalMax; }
    public void setFocalMax(Double focalMax) { this.focalMax = focalMax; }

    public Double getLargestApertureWide() { return largestApertureWide; }
    public void setLargestApertureWide(Double largestApertureWide) { this.largestApertureWide = largestApertureWide; }

    public Double getLargestApertureTele() { return largestApertureTele; }
    public void setLargestApertureTele(Double largestApertureTele) { this.largestApertureTele = largestApertureTele; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }

    public ApertureMechanism getApertureMechanism() { return apertureMechanism; }
    public void setApertureMechanism(ApertureMechanism apertureMechanism) { this.apertureMechanism = apertureMechanism; }

    public FocusDrive getFocusDrive() { return focusDrive; }
    public void setFocusDrive(FocusDrive focusDrive) { this.focusDrive = focusDrive; }

    public Boolean getStabilised() { return stabilised; }
    public void setStabilised(Boolean stabilised) { this.stabilised = stabilised; }

    public Boolean getOftenSoldAsKit() { return oftenSoldAsKit; }
    public void setOftenSoldAsKit(Boolean oftenSoldAsKit) { this.oftenSoldAsKit = oftenSoldAsKit; }
}
