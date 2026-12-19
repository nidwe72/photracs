package photracs.model;

import jakarta.persistence.*;

/**
 * A coupling generation of a mount, e.g. Nikon F Pre-AI, AI, AI-S
 * (lenses.md L18.6, decision VA; V0030). Every mount has one generation
 * "unknown" (decision KN), so a lens always has one.
 */
@Entity
@Table(name = "CAMERA_LENS_MOUNT_GENERATION",
        indexes = @Index(name = "idx_camera_lens_mount_generation_mount", columnList = "mount_id"))
public class CameraLensMountGeneration {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "mount_id", nullable = false)
    private CameraLensMount mount;

    @Column(name = "name")
    private String name;

    @Column(name = "from_year")
    private Integer fromYear;

    @Column(name = "to_year")
    private Integer toYear;

    @Column(name = "note", length = 1000)
    private String note;

    /** {@code <mount id>#<slug>}, e.g. {@code nikon-f#unknown} (L18.18). */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensMount getMount() { return mount; }
    public void setMount(CameraLensMount mount) { this.mount = mount; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
