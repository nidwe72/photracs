package photracs.model;

import jakarta.persistence.*;

/**
 * One size of a shutter, e.g. Copal 0, 1, 3, with its cell thread
 * (lenses.md L18.8, decision SH; V0036). The shutter "unknown" has one size
 * "unknown" ({@code shutter:unknown:unknown}, decisions US, KN).
 */
@Entity
@Table(name = "CAMERA_LENS_SHUTTER_SIZE",
        indexes = {
                @Index(name = "idx_camera_lens_shutter_size_shutter", columnList = "shutter_id"),
                @Index(name = "uk_camera_lens_shutter_size_source_key", columnList = "source_key", unique = true)})
public class CameraLensShutterSize {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "shutter_id", nullable = false)
    private CameraLensShutter shutter;

    /** The size designation, e.g. "0", "00", "3". */
    @Column(name = "size")
    private String size;

    @Column(name = "cell_thread")
    private String cellThread;

    /** {@code shutter:<slug>:<size>}, e.g. {@code shutter:copal:3} (L18.18). */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensShutter getShutter() { return shutter; }
    public void setShutter(CameraLensShutter shutter) { this.shutter = shutter; }

    public String getSize() { return size; }
    public void setSize(String size) { this.size = size; }

    public String getCellThread() { return cellThread; }
    public void setCellThread(String cellThread) { this.cellThread = cellThread; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
