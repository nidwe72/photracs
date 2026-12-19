package photracs.model;

import jakarta.persistence.*;

@Entity
@Table(name = "CAMERA_PRODUCER")
public class CameraProducer {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /**
     * The company that has this role (lenses.md L3.4). Name and founding
     * years are the company's (the producer's own name, foundationYear and
     * shutdownYear were dropped in lens phase L3c, migration V0012).
     */
    @ManyToOne
    @JoinColumn(name = "company_id")
    private PhotoEquipmentCompany company;

    /** Start of the role: the company's {@code camera_from}. */
    @Column(name = "from_year")
    private Integer fromYear;

    /** End of the role; empty: ongoing. */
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
