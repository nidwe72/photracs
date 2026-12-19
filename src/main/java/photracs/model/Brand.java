package photracs.model;

import jakarta.persistence.*;

/**
 * A brand that is a pure label, not a company of its own (lenses.md L18.9;
 * decisions WM, MB, PB, BR; phase B6, V0049), e.g. Voigtländer at Rollei
 * 1972–1999 and at Cosina from 1999. Its owners and licensees over time are
 * {@link BrandOwnership} rows; a lens model may point to it as "sold under".
 * Trade brands such as Vivitar stay companies and producers (BR).
 */
@Entity
@Table(name = "BRAND",
        indexes = @Index(name = "uk_brand_source_key", columnList = "source_key", unique = true))
public class Brand {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "name", nullable = false)
    private String name;

    @Column(name = "note", length = 1000)
    private String note;

    /** {@code brand:<maker id>} or {@code brand:<slug>}, e.g. {@code brand:voigtlaender} (L18.18). */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
