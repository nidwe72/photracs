package photracs.model;

import jakarta.persistence.*;

/** An official name of a company for a period (lenses.md L3.3). */
@Entity
@Table(name = "COMPANY_NAME")
public class CompanyName {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "company_id", nullable = false)
    private PhotoEquipmentCompany company;

    @Column(name = "name")
    private String name;

    @Column(name = "from_year")
    private Integer fromYear;

    /** Empty: still valid. */
    @Column(name = "to_year")
    private Integer toYear;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public PhotoEquipmentCompany getCompany() { return company; }
    public void setCompany(PhotoEquipmentCompany company) { this.company = company; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }
}
