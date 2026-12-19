package photracs.model;

import jakarta.persistence.*;

/**
 * A patent (lenses.md L18.10, L18.18; decisions SG, MP, XF P5; phase B8, V0056). The key is the
 * country plus the number without leading zeros ({@code patent:DE74437}); the kind code only where the
 * source gives it, never guessed; the raw numbers as written in the sources. Not a source of its own:
 * a source claim can point to it (SK).
 */
@Entity
@Table(name = "PATENT",
        indexes = {
                @Index(name = "uk_patent_source_key", columnList = "source_key", unique = true)})
public class Patent {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "country", nullable = false)
    private String country;

    /** Without leading zeros; Japanese era and publication numbers as written. */
    @Column(name = "number", nullable = false)
    private String number;

    @Column(name = "kind_code")
    private String kindCode;

    /** The numbers as the sources write them, joined with "; ". */
    @Column(name = "raw_number")
    private String rawNumber;

    @Column(name = "assignee")
    private String assignee;

    @Column(name = "inventor")
    private String inventor;

    /** ISO date {@code YYYY-MM-DD} as text (as the market price date). */
    @Column(name = "filed_date")
    private String filedDate;

    /** ISO date {@code YYYY-MM-DD} as text. */
    @Column(name = "granted_date")
    private String grantedDate;

    /** Link to the PDF. */
    @Column(name = "link", length = 1000)
    private String link;

    @Column(name = "note", length = 1000)
    private String note;

    /** {@code patent:<country><number>} (L18.18, XF P5). */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getCountry() { return country; }
    public void setCountry(String country) { this.country = country; }

    public String getNumber() { return number; }
    public void setNumber(String number) { this.number = number; }

    public String getKindCode() { return kindCode; }
    public void setKindCode(String kindCode) { this.kindCode = kindCode; }

    public String getRawNumber() { return rawNumber; }
    public void setRawNumber(String rawNumber) { this.rawNumber = rawNumber; }

    public String getAssignee() { return assignee; }
    public void setAssignee(String assignee) { this.assignee = assignee; }

    public String getInventor() { return inventor; }
    public void setInventor(String inventor) { this.inventor = inventor; }

    public String getFiledDate() { return filedDate; }
    public void setFiledDate(String filedDate) { this.filedDate = filedDate; }

    public String getGrantedDate() { return grantedDate; }
    public void setGrantedDate(String grantedDate) { this.grantedDate = grantedDate; }

    public String getLink() { return link; }
    public void setLink(String link) { this.link = link; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
