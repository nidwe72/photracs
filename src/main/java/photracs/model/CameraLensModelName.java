package photracs.model;

import jakarta.persistence.*;

/**
 * A further name of a lens model: engraved, catalogue, regional, code or
 * former, with years (lenses.md L18.11, decision ND; phase B7, V0047). Names
 * stay as written in the source. A {@code from} the source gives only as a
 * range or circa keeps its earliest year and says the rest in the note.
 */
@Entity
@Table(name = "CAMERA_LENS_MODEL_NAME",
        indexes = @Index(name = "idx_camera_lens_model_name_model", columnList = "model_id"))
public class CameraLensModelName {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "model_id", nullable = false)
    private CameraLensModel model;

    @Column(name = "name", nullable = false)
    private String name;

    @Enumerated(EnumType.STRING)
    @Column(name = "kind", nullable = false)
    private CameraLensModelNameKind kind;

    @Column(name = "from_year")
    private Integer fromYear;

    @Column(name = "to_year")
    private Integer toYear;

    @Column(name = "note", length = 1000)
    private String note;

    /**
     * The version an order code belongs to (kind CODE, decision VT; phase B3,
     * V0051); empty for the other names. A name saved with a version gets the
     * version's model, and kind CODE when it has none (the order code form of
     * the version shows only the code).
     */
    @ManyToOne
    @JoinColumn(name = "version_id")
    private CameraLensVersion version;

    @PrePersist
    @PreUpdate
    void modelFromVersion() {
        if (version != null) {
            model = version.getModel();
            if (kind == null) {
                kind = CameraLensModelNameKind.CODE;
            }
        }
    }

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensModel getModel() { return model; }
    public void setModel(CameraLensModel model) { this.model = model; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public CameraLensModelNameKind getKind() { return kind; }
    public void setKind(CameraLensModelNameKind kind) { this.kind = kind; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public CameraLensVersion getVersion() { return version; }
    public void setVersion(CameraLensVersion version) { this.version = version; }
}
