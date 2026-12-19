package photracs.model;

import jakarta.persistence.*;

/**
 * One version of a lens model, between model and lens (lenses.md L18.5,
 * decisions VK, VF; V0030). Each model has one version {@code <model key>/v1}
 * until the export brings the real ones (B3). The label shown in selects and
 * tables is computed, not stored: the model name, plus " · " and the
 * {@link #name} when it is not empty (VN).
 */
@Entity
@Table(name = "CAMERA_LENS_VERSION",
        indexes = @Index(name = "idx_camera_lens_version_model", columnList = "model_id"))
public class CameraLensVersion {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "model_id", nullable = false)
    private CameraLensModel model;

    /** Optional, English, e.g. "II" (VN, DS2); empty for the one version of A3a-1. */
    @Column(name = "name")
    private String name;

    /** Plain text, e.g. a built-in hood (VNO). */
    @Column(name = "note", length = 1000)
    private String note;

    /*
     * Dating (decision MDT): the same eight fields as on the model. Empty
     * until the export brings real versions with years; until then the
     * model dating is the one to edit (VY).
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

    /** {@code <model key>/v<n>} (L18.18). */
    @Column(name = "source_key")
    private String sourceKey;

    /*
     * Version facts (lenses.md L18.14, decisions VF, AN, MD; phase B3, V0051).
     * Empty means not known. Filters, order codes and prices when new are
     * lists of their own (CameraLensVersionFilterSystem, CameraLensModelName
     * of kind CODE, CameraLensPrice).
     */

    @Column(name = "weight_g")
    private Double weightG;

    @Column(name = "diameter_mm")
    private Double diameterMm;

    @Column(name = "length_mm")
    private Double lengthMm;

    @Column(name = "min_focus_m")
    private Double minFocusM;

    /** As a ratio, e.g. 0.17 for 1:6. */
    @Column(name = "max_magnification")
    private Double maxMagnification;

    @Column(name = "aperture_blades")
    private Integer apertureBlades;

    @Column(name = "rounded_blades")
    private Boolean roundedBlades;

    /** The smallest aperture, e.g. 22 for f/22 (AN). */
    @Column(name = "smallest_aperture")
    private Double smallestAperture;

    /** Optional (AN); empty = not known. */
    @Enumerated(EnumType.STRING)
    @Column(name = "aperture_scale")
    private ApertureScale apertureScale;

    @ManyToOne
    @JoinColumn(name = "hood_id")
    private LensHood hood;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensModel getModel() { return model; }
    public void setModel(CameraLensModel model) { this.model = model; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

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

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }

    public Double getWeightG() { return weightG; }
    public void setWeightG(Double weightG) { this.weightG = weightG; }

    public Double getDiameterMm() { return diameterMm; }
    public void setDiameterMm(Double diameterMm) { this.diameterMm = diameterMm; }

    public Double getLengthMm() { return lengthMm; }
    public void setLengthMm(Double lengthMm) { this.lengthMm = lengthMm; }

    public Double getMinFocusM() { return minFocusM; }
    public void setMinFocusM(Double minFocusM) { this.minFocusM = minFocusM; }

    public Double getMaxMagnification() { return maxMagnification; }
    public void setMaxMagnification(Double maxMagnification) { this.maxMagnification = maxMagnification; }

    public Integer getApertureBlades() { return apertureBlades; }
    public void setApertureBlades(Integer apertureBlades) { this.apertureBlades = apertureBlades; }

    public Boolean getRoundedBlades() { return roundedBlades; }
    public void setRoundedBlades(Boolean roundedBlades) { this.roundedBlades = roundedBlades; }

    public Double getSmallestAperture() { return smallestAperture; }
    public void setSmallestAperture(Double smallestAperture) { this.smallestAperture = smallestAperture; }

    public ApertureScale getApertureScale() { return apertureScale; }
    public void setApertureScale(ApertureScale apertureScale) { this.apertureScale = apertureScale; }

    public LensHood getHood() { return hood; }
    public void setHood(LensHood hood) { this.hood = hood; }
}
