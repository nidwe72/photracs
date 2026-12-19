package photracs.model;

import jakarta.persistence.*;

/**
 * A shutter size a lens on the mount Shutter was sold in, with years and
 * certainty (lenses.md L18.8, decisions SH, SR; V0036). A lens whose shutter
 * is not known has one option to the size "unknown"; no option means no
 * shutter information (decision US).
 */
@Entity
@Table(name = "CAMERA_LENS_SHUTTER_OPTION",
        indexes = {
                @Index(name = "idx_camera_lens_shutter_option_lens", columnList = "lens_id"),
                @Index(name = "idx_camera_lens_shutter_option_size", columnList = "size_id")})
public class CameraLensShutterOption {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "lens_id", nullable = false)
    private CameraLens lens;

    @ManyToOne(optional = false)
    @JoinColumn(name = "size_id", nullable = false)
    private CameraLensShutterSize size;

    @Column(name = "from_year")
    private Integer fromYear;

    @Column(name = "to_year")
    private Integer toYear;

    /** Required, UNKNOWN by default (L18.12, ND2). */
    @Enumerated(EnumType.STRING)
    @Column(name = "certainty", nullable = false)
    private Certainty certainty = Certainty.UNKNOWN;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLens getLens() { return lens; }
    public void setLens(CameraLens lens) { this.lens = lens; }

    public CameraLensShutterSize getSize() { return size; }
    public void setSize(CameraLensShutterSize size) { this.size = size; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public Certainty getCertainty() { return certainty; }
    public void setCertainty(Certainty certainty) { this.certainty = certainty; }
}
