package photracs.model;

import jakarta.persistence.*;

/**
 * A used-market price range of a lens model (lenses.md L18.16, decisions MD,
 * MU; phase B5, V0040): low and high in whole units of the currency, the
 * date the price was read, its source (one {@link Source} per web page,
 * L18.13) and an optional version text when the price is for one version
 * only (the thelensdb name of an entry with {@code variant: true}). The
 * spec's "date" is {@code priceDate}: an ISO date {@code YYYY-MM-DD} as text
 * (the dates are written by the import script; a text column avoids the
 * SQLite driver's epoch-millisecond dates).
 */
@Entity
@Table(name = "CAMERA_LENS_MARKET_PRICE",
        indexes = {
                @Index(name = "idx_camera_lens_market_price_model", columnList = "model_id"),
                @Index(name = "idx_camera_lens_market_price_source", columnList = "source_id")})
public class CameraLensMarketPrice {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "model_id", nullable = false)
    private CameraLensModel model;

    @Column(name = "low", nullable = false)
    private Integer low;

    @Column(name = "high", nullable = false)
    private Integer high;

    /** ISO 4217 code, e.g. USD. */
    @Column(name = "currency", nullable = false)
    private String currency;

    /** ISO date {@code YYYY-MM-DD}. */
    @Column(name = "price_date")
    private String priceDate;

    @Column(name = "version_text", length = 1000)
    private String versionText;

    @ManyToOne
    @JoinColumn(name = "source_id")
    private Source source;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensModel getModel() { return model; }
    public void setModel(CameraLensModel model) { this.model = model; }

    public Integer getLow() { return low; }
    public void setLow(Integer low) { this.low = low; }

    public Integer getHigh() { return high; }
    public void setHigh(Integer high) { this.high = high; }

    public String getCurrency() { return currency; }
    public void setCurrency(String currency) { this.currency = currency; }

    public String getPriceDate() { return priceDate; }
    public void setPriceDate(String priceDate) { this.priceDate = priceDate; }

    public String getVersionText() { return versionText; }
    public void setVersionText(String versionText) { this.versionText = versionText; }

    public Source getSource() { return source; }
    public void setSource(Source source) { this.source = source; }
}
