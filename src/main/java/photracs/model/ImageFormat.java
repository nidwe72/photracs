package photracs.model;

import jakarta.persistence.*;

/**
 * An image format, e.g. 35 mm full frame 24 × 36 (lenses.md L18.4,
 * decision OD; phase B2, V0045): the master table for a mount's default
 * format and a lens model's format. Width and height in mm, width the
 * longer side where the source gives it so.
 */
@Entity
@Table(name = "IMAGE_FORMAT",
        indexes = @Index(name = "uk_image_format_source_key", columnList = "source_key", unique = true))
public class ImageFormat {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "name", nullable = false)
    private String name;

    @Column(name = "width_mm")
    private Double widthMm;

    @Column(name = "height_mm")
    private Double heightMm;

    @Column(name = "note", length = 1000)
    private String note;

    /** {@code format:<slug>}, e.g. {@code format:24x36} (L18.18). */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public Double getWidthMm() { return widthMm; }
    public void setWidthMm(Double widthMm) { this.widthMm = widthMm; }

    public Double getHeightMm() { return heightMm; }
    public void setHeightMm(Double heightMm) { this.heightMm = heightMm; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
