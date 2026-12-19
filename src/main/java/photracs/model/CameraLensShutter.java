package photracs.model;

import jakarta.persistence.*;

/**
 * A leaf shutter type, e.g. Compur or Copal (lenses.md L18.8, decision SH;
 * V0036). It always belongs to a shutter producer (decision USP); the
 * shared row "unknown" ({@code shutter:unknown}, decision US) belongs to
 * the company "unknown".
 */
@Entity
@Table(name = "CAMERA_LENS_SHUTTER",
        indexes = {
                @Index(name = "idx_camera_lens_shutter_producer", columnList = "producer_id"),
                @Index(name = "uk_camera_lens_shutter_source_key", columnList = "source_key", unique = true)})
public class CameraLensShutter {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "producer_id", nullable = false)
    private CameraLensShutterProducer producer;

    @Column(name = "name")
    private String name;

    @Column(name = "from_year")
    private Integer fromYear;

    @Column(name = "to_year")
    private Integer toYear;

    /** {@code shutter:<slug>}, e.g. {@code shutter:copal} (L18.18). */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensShutterProducer getProducer() { return producer; }
    public void setProducer(CameraLensShutterProducer producer) { this.producer = producer; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
