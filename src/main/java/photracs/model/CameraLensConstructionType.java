package photracs.model;

import jakarta.persistence.*;

/**
 * A construction type, e.g. "Cooke triplet" (lenses.md L18.10, decision CT; phase B8, V0056): one
 * self-referencing tree table, no parent = main type, any depth; master data with list and form.
 */
@Entity
@Table(name = "CAMERA_LENS_CONSTRUCTION_TYPE",
        indexes = {
                @Index(name = "uk_camera_lens_construction_type_source_key", columnList = "source_key", unique = true),
                @Index(name = "idx_camera_lens_construction_type_parent", columnList = "parent_id")})
public class CameraLensConstructionType {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "name", nullable = false)
    private String name;

    /** The broader type; empty for a main type. */
    @ManyToOne
    @JoinColumn(name = "parent_id")
    private CameraLensConstructionType parent;

    /** Year the type appeared. */
    @Column(name = "from_year")
    private Integer fromYear;

    @Column(name = "note", length = 1000)
    private String note;

    /** {@code ctype:<slug>}, e.g. {@code ctype:cooke-triplet} (L18.18). */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public CameraLensConstructionType getParent() { return parent; }
    public void setParent(CameraLensConstructionType parent) { this.parent = parent; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
