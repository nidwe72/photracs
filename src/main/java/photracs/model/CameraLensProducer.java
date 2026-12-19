package photracs.model;

import jakarta.persistence.*;

/** The role "makes lenses" of a company, with its period (lenses.md L3.4). */
@Entity
@Table(name = "CAMERA_LENS_PRODUCER")
public class CameraLensProducer {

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
