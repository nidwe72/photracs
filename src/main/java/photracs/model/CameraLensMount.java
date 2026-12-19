package photracs.model;

import jakarta.persistence.*;

@Entity
@Table(name = "CAMERA_LENS_MOUNT",
        indexes = @Index(name = "idx_camera_lens_mount_default_format", columnList = "default_format_id"))
public class CameraLensMount {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "name")
    private String name;

    /** The mount's designer; empty for mounts from the lens source. */
    @ManyToOne
    @JoinColumn(name = "producer_id")
    private CameraProducer producer;

    /**
     * How the lens attaches (lenses.md L3.5, L18.6); NOT NULL since phase B2 (decision MKN, V0045), UNKNOWN
     * by default like the column (a mount made outside the mount form, e.g. a test form); the mount form
     * makes the kind mandatory.
     */
    @Enumerated(EnumType.STRING)
    @Column(name = "kind", nullable = false)
    private CameraLensMountKind kind = CameraLensMountKind.UNKNOWN;

    /** Flange distance in mm, only where known. */
    @Column(name = "flange_mm")
    private Double flangeMm;

    /** Thread size of a THREAD mount, e.g. {@code M42×1} (decision SH; phase B2). */
    @Column(name = "thread_size")
    private String threadSize;

    /** The format a lens on this mount usually covers (decision OD; phase B2). */
    @ManyToOne
    @JoinColumn(name = "default_format_id")
    private ImageFormat defaultFormat;

    @Column(name = "from_year")
    private Integer fromYear;

    @Column(name = "to_year")
    private Integer toYear;

    @Column(name = "note", length = 1000)
    private String note;

    /** {@code mount:<id>} for mounts from the lens source. */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public CameraProducer getProducer() { return producer; }
    public void setProducer(CameraProducer producer) { this.producer = producer; }

    public CameraLensMountKind getKind() { return kind; }
    public void setKind(CameraLensMountKind kind) { this.kind = kind; }

    public Double getFlangeMm() { return flangeMm; }
    public void setFlangeMm(Double flangeMm) { this.flangeMm = flangeMm; }

    public String getThreadSize() { return threadSize; }
    public void setThreadSize(String threadSize) { this.threadSize = threadSize; }

    public ImageFormat getDefaultFormat() { return defaultFormat; }
    public void setDefaultFormat(ImageFormat defaultFormat) { this.defaultFormat = defaultFormat; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
