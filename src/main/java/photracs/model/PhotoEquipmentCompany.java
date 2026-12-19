package photracs.model;

import jakarta.persistence.*;

/** Who a company is, independent of what it makes (lenses.md L3.2). */
@Entity
@Table(name = "PHOTO_EQUIPMENT_COMPANY")
public class PhotoEquipmentCompany {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /** Short current name for lists ("Nikon"). */
    @Column(name = "name")
    private String name;

    /** The full source name including the part in brackets (L16, O1). */
    @Column(name = "full_name")
    private String fullName;

    @Column(name = "founded_year")
    private Integer foundedYear;

    /** Empty: active or unknown (L16). */
    @Column(name = "closed_year")
    private Integer closedYear;

    /**
     * Free text; the import fills it with the rare relation kinds that are no
     * {@link CompanyRelation} ("design licence", "training" ...; decisions RK,
     * NH; phase B6, V0049), one per line.
     */
    @Column(name = "note", length = 4000)
    private String note;

    /** Where the row came from, e.g. {@code maker:nikon} (L3.1). */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public String getFullName() { return fullName; }
    public void setFullName(String fullName) { this.fullName = fullName; }

    public Integer getFoundedYear() { return foundedYear; }
    public void setFoundedYear(Integer foundedYear) { this.foundedYear = foundedYear; }

    public Integer getClosedYear() { return closedYear; }
    public void setClosedYear(Integer closedYear) { this.closedYear = closedYear; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
