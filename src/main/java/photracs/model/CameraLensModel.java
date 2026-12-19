package photracs.model;

import jakarta.persistence.*;

/**
 * What all versions of a lens share: producer, name, optics (lenses.md
 * L3.6). Same producer + same optics = same model; mount, period and
 * mechanics may differ per {@link CameraLens}.
 */
@Entity
@Table(name = "CAMERA_LENS_MODEL",
        indexes = {
                @Index(name = "idx_camera_lens_model_producer", columnList = "producer_id"),
                @Index(name = "idx_camera_lens_model_format", columnList = "format_id"),
                @Index(name = "idx_camera_lens_model_sold_under", columnList = "sold_under_id")})
public class CameraLensModel {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne
    @JoinColumn(name = "producer_id")
    private CameraLensProducer producer;

    @Column(name = "name")
    private String name;

    /*
     * Focal kind, focal and apertures live on the lens (decision KF; V0032
     * copied them, V0033 moved the screens); the model's fields and its
     * focal / aperture text columns were dropped in A3c-1 (V0034, decision
     * FT): the name already holds the focal.
     */

    @Enumerated(EnumType.STRING)
    @Column(name = "kind")
    private CameraLensKind kind;

    /*
     * Dating (lenses.md L18.12, decision MDT, V0027): the year of first
     * appearance and the end year as ranges (earliest / latest; an exact
     * year is earliest = latest), with circa, ongoing, a certainty and a
     * reason. They replaced year, yearTo and doubtful (dropped in A2d,
     * V0029).
     */

    /** Earliest year of first appearance. */
    @Column(name = "from_earliest")
    private Integer fromEarliest;

    /** Latest year of first appearance. */
    @Column(name = "from_latest")
    private Integer fromLatest;

    /** The from years are approximate; required, false by default. */
    @Column(name = "from_circa", nullable = false)
    private Boolean fromCirca = false;

    /** Earliest end year. */
    @Column(name = "to_earliest")
    private Integer toEarliest;

    /** Latest end year. */
    @Column(name = "to_latest")
    private Integer toLatest;

    /** Still made or sold (then the to years stay empty); required, false by default. */
    @Column(name = "to_ongoing", nullable = false)
    private Boolean toOngoing = false;

    /** How sure the dating is; required, UNKNOWN by default (ND2). */
    @Enumerated(EnumType.STRING)
    @Column(name = "dating_certainty", nullable = false)
    private Certainty datingCertainty = Certainty.UNKNOWN;

    /** Why these years (free text). */
    @Column(name = "dating_reason")
    private String datingReason;

    /** The pure brand the model is sold under, only when there is one (decisions WM, PB; phase B6). */
    @ManyToOne
    @JoinColumn(name = "sold_under_id")
    private Brand soldUnder;

    /** Image format the lens covers, only where known; empty means "see the mount's default" (decision OD; B2). */
    @ManyToOne
    @JoinColumn(name = "format_id")
    private ImageFormat format;

    /** Image circle in mm, only where known (decision OD; B2). */
    @Column(name = "image_circle_mm")
    private Double imageCircleMm;

    /** One English line about the model, without the facts kept as fields (decisions DS, DS2; B7). */
    @Column(name = "summary")
    private String summary;

    /** The English page intro, a long text (decisions DS, DS2; B7). */
    @Column(name = "description", length = 4000)
    private String description;

    @Column(name = "milestone")
    private Boolean milestone;

    /** Why the model is a milestone (decision MD; B7). */
    @Column(name = "milestone_reason", length = 1000)
    private String milestoneReason;

    /**
     * Free text; also what the old focal/aperture texts said beyond the
     * numbers, as "Focal: … · Aperture: …" (V0018); since B7 (V0047) also
     * the English rest of the source notes (LN), after " · " where the
     * focal text was there.
     */
    @Column(name = "note", length = 1000)
    private String note;

    @Column(name = "source_key")
    private String sourceKey;

    /** For lens type CONVERTER only, e.g. 1.4 or 0.75 (decision LF; phase B3, V0051). */
    @Column(name = "converter_factor")
    private Double converterFactor;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensProducer getProducer() { return producer; }
    public void setProducer(CameraLensProducer producer) { this.producer = producer; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public CameraLensKind getKind() { return kind; }
    public void setKind(CameraLensKind kind) { this.kind = kind; }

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

    public Brand getSoldUnder() { return soldUnder; }
    public void setSoldUnder(Brand soldUnder) { this.soldUnder = soldUnder; }

    public ImageFormat getFormat() { return format; }
    public void setFormat(ImageFormat format) { this.format = format; }

    public Double getImageCircleMm() { return imageCircleMm; }
    public void setImageCircleMm(Double imageCircleMm) { this.imageCircleMm = imageCircleMm; }

    public String getSummary() { return summary; }
    public void setSummary(String summary) { this.summary = summary; }

    public String getDescription() { return description; }
    public void setDescription(String description) { this.description = description; }

    public String getMilestoneReason() { return milestoneReason; }
    public void setMilestoneReason(String milestoneReason) { this.milestoneReason = milestoneReason; }

    public Boolean getMilestone() { return milestone; }
    public void setMilestone(Boolean milestone) { this.milestone = milestone; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }

    public Double getConverterFactor() { return converterFactor; }
    public void setConverterFactor(Double converterFactor) { this.converterFactor = converterFactor; }
}
