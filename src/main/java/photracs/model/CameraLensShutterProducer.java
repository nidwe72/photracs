package photracs.model;

import jakarta.persistence.*;

/**
 * The role "makes shutters" of a company, with its period, like the camera
 * and lens producer roles (lenses.md L18.8, decisions SH, WM; V0036). The
 * company "unknown" ({@code maker:unknown}) has this role and owns the
 * shutter "unknown" (decision USP).
 */
@Entity
@Table(name = "CAMERA_LENS_SHUTTER_PRODUCER",
        indexes = @Index(name = "idx_camera_lens_shutter_producer_company", columnList = "company_id"))
public class CameraLensShutterProducer {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "company_id", nullable = false)
    private PhotoEquipmentCompany company;

    @Column(name = "from_year")
    private Integer fromYear;

    /** Empty: ongoing. */
    @Column(name = "to_year")
    private Integer toYear;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public PhotoEquipmentCompany getCompany() { return company; }
    public void setCompany(PhotoEquipmentCompany company) { this.company = company; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }
}
