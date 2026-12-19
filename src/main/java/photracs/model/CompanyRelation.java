package photracs.model;

import jakarta.persistence.*;

/**
 * A relation between two companies over time (lenses.md L18.9; decisions
 * MB, RK; phase B6, V0049): takeover, merger, contract work, distribution,
 * spin-off, partnership. Since the export v2 (phase B6b, V0054; decision
 * RDR, lenses.md L18.33) {@code company} is the acting party when
 * {@code directed} is true (TAKEOVER buyer, SPIN_OFF parent, CONTRACT client,
 * DISTRIBUTION distributor) and {@code otherCompany} the one it acts on;
 * MERGER and PARTNER have no direction ({@code directed} false). The two
 * must differ (table CHECK and the form rule {@code companyRelationOtherValid}).
 */
@Entity
@Table(name = "COMPANY_RELATION",
        indexes = {
                @Index(name = "idx_company_relation_company", columnList = "company_id"),
                @Index(name = "idx_company_relation_other", columnList = "other_company_id")})
public class CompanyRelation {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "company_id", nullable = false)
    private PhotoEquipmentCompany company;

    @ManyToOne(optional = false)
    @JoinColumn(name = "other_company_id", nullable = false)
    private PhotoEquipmentCompany otherCompany;

    @Enumerated(EnumType.STRING)
    @Column(name = "kind", nullable = false)
    private CompanyRelationKind kind;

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

    /** True: {@code company} acts on {@code otherCompany}; false: no direction (B6b, V0054). */
    @Column(name = "directed", nullable = false)
    private Boolean directed = false;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public PhotoEquipmentCompany getCompany() { return company; }
    public void setCompany(PhotoEquipmentCompany company) { this.company = company; }

    public PhotoEquipmentCompany getOtherCompany() { return otherCompany; }
    public void setOtherCompany(PhotoEquipmentCompany otherCompany) { this.otherCompany = otherCompany; }

    public CompanyRelationKind getKind() { return kind; }
    public void setKind(CompanyRelationKind kind) { this.kind = kind; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public Certainty getCertainty() { return certainty; }
    public void setCertainty(Certainty certainty) { this.certainty = certainty; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public Boolean getDirected() { return directed; }
    public void setDirected(Boolean directed) { this.directed = directed; }
}
