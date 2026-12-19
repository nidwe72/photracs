package photracs.model;

import jakarta.persistence.*;

/**
 * A relation of a lens model to another model, or only to a company
 * (lenses.md L18.11; decisions SG, WM, MV, review 9 F6; phase B7, V0047).
 * "From" is the copy, the licensee, the rebadge or the successor; "to" is
 * the original model, or only its company when the source names no model
 * (one of the two is required: a table CHECK and the form rule
 * {@code modelRelationTargetValid}). Only for rebadge, licence, copy or
 * succession, or when no construction is known.
 */
@Entity
@Table(name = "CAMERA_LENS_MODEL_RELATION",
        indexes = {
                @Index(name = "idx_camera_lens_model_relation_from", columnList = "from_model_id"),
                @Index(name = "idx_camera_lens_model_relation_to_model", columnList = "to_model_id"),
                @Index(name = "idx_camera_lens_model_relation_to_company", columnList = "to_company_id")})
public class CameraLensModelRelation {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /** The copy, licensee, rebadge or successor. */
    @ManyToOne(optional = false)
    @JoinColumn(name = "from_model_id", nullable = false)
    private CameraLensModel fromModel;

    @Enumerated(EnumType.STRING)
    @Column(name = "kind", nullable = false)
    private CameraLensModelRelationKind kind;

    /** The original model; empty when the source names only its company. */
    @ManyToOne
    @JoinColumn(name = "to_model_id")
    private CameraLensModel toModel;

    /** Only the original's company, when no model is known. */
    @ManyToOne
    @JoinColumn(name = "to_company_id")
    private PhotoEquipmentCompany toCompany;

    /** Required, UNKNOWN by default (review 9 F11). */
    @Enumerated(EnumType.STRING)
    @Column(name = "certainty", nullable = false)
    private Certainty certainty = Certainty.UNKNOWN;

    @Column(name = "note", length = 1000)
    private String note;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensModel getFromModel() { return fromModel; }
    public void setFromModel(CameraLensModel fromModel) { this.fromModel = fromModel; }

    public CameraLensModelRelationKind getKind() { return kind; }
    public void setKind(CameraLensModelRelationKind kind) { this.kind = kind; }

    public CameraLensModel getToModel() { return toModel; }
    public void setToModel(CameraLensModel toModel) { this.toModel = toModel; }

    public PhotoEquipmentCompany getToCompany() { return toCompany; }
    public void setToCompany(PhotoEquipmentCompany toCompany) { this.toCompany = toCompany; }

    public Certainty getCertainty() { return certainty; }
    public void setCertainty(Certainty certainty) { this.certainty = certainty; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }
}
