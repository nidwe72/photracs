package photracs.model;

import jakarta.persistence.*;

/**
 * A price when new of a version (lenses.md L18.16, decisions LF, VF; phase B3, V0051): amount,
 * currency, year, market (country) and source.
 */
@Entity
@Table(name = "CAMERA_LENS_PRICE",
        indexes = {
                @Index(name = "idx_camera_lens_price_version", columnList = "version_id")})
public class CameraLensPrice {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "version_id", nullable = false)
    private CameraLensVersion version;

    @Column(name = "amount", nullable = false)
    private Double amount;

    /** ISO 4217 code, e.g. JPY. */
    @Column(name = "currency", nullable = false)
    private String currency;

    @Column(name = "year")
    private Integer year;

    /** Country or market, e.g. Japan. */
    @Column(name = "market")
    private String market;

    @Column(name = "note", length = 1000)
    private String note;

    @ManyToOne
    @JoinColumn(name = "source_id")
    private Source source;


    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensVersion getVersion() { return version; }
    public void setVersion(CameraLensVersion version) { this.version = version; }

    public Double getAmount() { return amount; }
    public void setAmount(Double amount) { this.amount = amount; }

    public String getCurrency() { return currency; }
    public void setCurrency(String currency) { this.currency = currency; }

    public Integer getYear() { return year; }
    public void setYear(Integer year) { this.year = year; }

    public String getMarket() { return market; }
    public void setMarket(String market) { this.market = market; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public Source getSource() { return source; }
    public void setSource(Source source) { this.source = source; }
}
