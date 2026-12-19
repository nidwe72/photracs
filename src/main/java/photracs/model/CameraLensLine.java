package photracs.model;

import jakarta.persistence.*;

/**
 * A product line of one lens producer (lenses.md L18.11; decisions LM, SF, ML; phase B10, V0061): name,
 * producer, kind, years, note, and the models in it ({@link CameraLensLineMember}). A line of kind GROUP is
 * the parent of other lines. A line is not a mount system, not a coupling generation and not a
 * construction type (SF, ML).
 */
@Entity
@Table(name = "CAMERA_LENS_LINE",
        indexes = {
                @Index(name = "uk_camera_lens_line_source_key", columnList = "source_key", unique = true),
                @Index(name = "idx_camera_lens_line_producer", columnList = "producer_id"),
                @Index(name = "idx_camera_lens_line_parent", columnList = "parent_id")})
public class CameraLensLine {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "name", nullable = false)
    private String name;

    @ManyToOne(optional = false)
    @JoinColumn(name = "producer_id", nullable = false)
    private CameraLensProducer producer;

    @Enumerated(EnumType.STRING)
    @Column(name = "kind", nullable = false)
    private CameraLensLineKind kind;

    /** The GROUP line this line belongs to; empty for a line of no group. */
    @ManyToOne
    @JoinColumn(name = "parent_id")
    private CameraLensLine parent;

    @Column(name = "from_year")
    private Integer fromYear;

    @Column(name = "to_year")
    private Integer toYear;

    @Column(name = "note", length = 1000)
    private String note;

    /** {@code line:<maker>:<slug>} (L18.18). */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public CameraLensProducer getProducer() { return producer; }
    public void setProducer(CameraLensProducer producer) { this.producer = producer; }

    public CameraLensLineKind getKind() { return kind; }
    public void setKind(CameraLensLineKind kind) { this.kind = kind; }

    public CameraLensLine getParent() { return parent; }
    public void setParent(CameraLensLine parent) { this.parent = parent; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
