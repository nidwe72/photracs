package photracs.model;

import jakarta.persistence.*;

/**
 * Who really built a lens model, only when it is not its producer (lenses.md
 * L18.9; decisions PB, WM, MB; phase B6, V0049): Voigtländer is the
 * producer, Cosina the builder. A company, or only a text when the source
 * names no company of photracs ("Korea", "outside suppliers"); one of the
 * two is required (table CHECK and the form rule
 * {@code modelBuilderCompanyOrTextValid}). With a company the text may add
 * what the source says beyond its name ("Tamron (OEM)").
 */
@Entity
@Table(name = "CAMERA_LENS_MODEL_BUILDER",
        indexes = {
                @Index(name = "idx_camera_lens_model_builder_model", columnList = "model_id"),
                @Index(name = "idx_camera_lens_model_builder_company", columnList = "company_id")})
public class CameraLensModelBuilder {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "model_id", nullable = false)
    private CameraLensModel model;

    @ManyToOne
    @JoinColumn(name = "company_id")
    private PhotoEquipmentCompany company;

    @Column(name = "text")
    private String text;

    @Column(name = "from_year")
    private Integer fromYear;

    @Column(name = "to_year")
    private Integer toYear;

    /** Required, UNKNOWN by default (review 9 F11). */
    @Enumerated(EnumType.STRING)
    @Column(name = "certainty", nullable = false)
    private Certainty certainty = Certainty.UNKNOWN;

    @Column(name = "note", length = 1000)
    private String note;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensModel getModel() { return model; }
    public void setModel(CameraLensModel model) { this.model = model; }

    public PhotoEquipmentCompany getCompany() { return company; }
    public void setCompany(PhotoEquipmentCompany company) { this.company = company; }

    public String getText() { return text; }
    public void setText(String text) { this.text = text; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public Certainty getCertainty() { return certainty; }
    public void setCertainty(Certainty certainty) { this.certainty = certainty; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }
}
