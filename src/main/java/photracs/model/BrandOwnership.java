package photracs.model;

import jakarta.persistence.*;

/**
 * A company that owned a brand, or used it under licence, for a period
 * (lenses.md L18.9; decisions MB, PB; phase B6, V0049).
 */
@Entity
@Table(name = "BRAND_OWNERSHIP",
        indexes = {
                @Index(name = "idx_brand_ownership_brand", columnList = "brand_id"),
                @Index(name = "idx_brand_ownership_company", columnList = "company_id")})
public class BrandOwnership {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "brand_id", nullable = false)
    private Brand brand;

    @ManyToOne(optional = false)
    @JoinColumn(name = "company_id", nullable = false)
    private PhotoEquipmentCompany company;

    @Enumerated(EnumType.STRING)
    @Column(name = "kind", nullable = false)
    private BrandOwnershipKind kind;

    @Column(name = "from_year")
    private Integer fromYear;

    /** Empty: still the owner or licensee, or not known. */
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

    public Brand getBrand() { return brand; }
    public void setBrand(Brand brand) { this.brand = brand; }

    public PhotoEquipmentCompany getCompany() { return company; }
    public void setCompany(PhotoEquipmentCompany company) { this.company = company; }

    public BrandOwnershipKind getKind() { return kind; }
    public void setKind(BrandOwnershipKind kind) { this.kind = kind; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public Certainty getCertainty() { return certainty; }
    public void setCertainty(Certainty certainty) { this.certainty = certainty; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }
}
