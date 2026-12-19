package photracs.model;

import jakarta.persistence.*;

/**
 * The link of a lens model to a construction (lenses.md L18.10; decisions SG, PC; phase B8, V0056):
 * its own design or a type example, with a certainty. Refuted links are not links but a note on the
 * model (PC). The model shows its counts through these links, read-only (NH).
 */
@Entity
@Table(name = "CAMERA_LENS_MODEL_CONSTRUCTION",
        indexes = {
                @Index(name = "uk_camera_lens_model_construction", columnList = "model_id,construction_id", unique = true),
                @Index(name = "idx_camera_lens_model_construction_construction", columnList = "construction_id")})
public class CameraLensModelConstruction {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "model_id", nullable = false)
    private CameraLensModel model;

    @ManyToOne(optional = false)
    @JoinColumn(name = "construction_id", nullable = false)
    private CameraLensConstruction construction;

    @Enumerated(EnumType.STRING)
    @Column(name = "kind", nullable = false)
    private CameraLensModelConstructionKind kind;

    /** Required, UNKNOWN by default. */
    @Enumerated(EnumType.STRING)
    @Column(name = "certainty", nullable = false)
    private Certainty certainty = Certainty.UNKNOWN;

    /** E.g. the old photracs counts of a model that differ from the construction (NHD). */
    @Column(name = "note", length = 1000)
    private String note;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensModel getModel() { return model; }
    public void setModel(CameraLensModel model) { this.model = model; }

    public CameraLensConstruction getConstruction() { return construction; }
    public void setConstruction(CameraLensConstruction construction) { this.construction = construction; }

    public CameraLensModelConstructionKind getKind() { return kind; }
    public void setKind(CameraLensModelConstructionKind kind) { this.kind = kind; }

    public Certainty getCertainty() { return certainty; }
    public void setCertainty(Certainty certainty) { this.certainty = certainty; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }
}
