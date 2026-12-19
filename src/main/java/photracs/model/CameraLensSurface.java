package photracs.model;

import jakarta.persistence.*;

/**
 * One surface of a construction's lens setup, front to back (lenses.md L18.10; decision LS; phase B9,
 * V0059): copied 1:1 from the knowhowAi patents DB, editable afterwards (UR). No calculation results.
 */
@Entity
@Table(name = "CAMERA_LENS_SURFACE",
        indexes = {@Index(name = "uk_camera_lens_surface", columnList = "construction_id,surface_index", unique = true)})
public class CameraLensSurface {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "construction_id", nullable = false)
    private CameraLensConstruction construction;

    /** 1 = the front surface. */
    @Column(name = "surface_index", nullable = false)
    private Integer surfaceIndex;

    /** Radius of curvature; empty = plane (or the stop). */
    @Column(name = "radius")
    private Double radius;

    /** Distance to the next surface. */
    @Column(name = "thickness")
    private Double thickness;

    /** Refractive index of the glass behind the surface; empty = air. */
    @Column(name = "nd")
    private Double nd;

    /** Abbe number of that glass. */
    @Column(name = "vd")
    private Double vd;

    @Column(name = "semi_diameter")
    private Double semiDiameter;

    /** The aperture stop. */
    @Column(name = "stop", nullable = false)
    private Boolean stop = false;

    @Column(name = "mirror", nullable = false)
    private Boolean mirror = false;

    /** Conic constant k (0 = sphere); empty = spherical. */
    @Column(name = "conic")
    private Double conic;

    /** Further values of the source as JSON (glass name, diffractive surface …). */
    @Column(name = "extra")
    private String extra;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensConstruction getConstruction() { return construction; }
    public void setConstruction(CameraLensConstruction construction) { this.construction = construction; }

    public Integer getSurfaceIndex() { return surfaceIndex; }
    public void setSurfaceIndex(Integer surfaceIndex) { this.surfaceIndex = surfaceIndex; }

    public Double getRadius() { return radius; }
    public void setRadius(Double radius) { this.radius = radius; }

    public Double getThickness() { return thickness; }
    public void setThickness(Double thickness) { this.thickness = thickness; }

    public Double getNd() { return nd; }
    public void setNd(Double nd) { this.nd = nd; }

    public Double getVd() { return vd; }
    public void setVd(Double vd) { this.vd = vd; }

    public Double getSemiDiameter() { return semiDiameter; }
    public void setSemiDiameter(Double semiDiameter) { this.semiDiameter = semiDiameter; }

    public Boolean getStop() { return stop; }
    public void setStop(Boolean stop) { this.stop = stop; }

    public Boolean getMirror() { return mirror; }
    public void setMirror(Boolean mirror) { this.mirror = mirror; }

    public Double getConic() { return conic; }
    public void setConic(Double conic) { this.conic = conic; }

    public String getExtra() { return extra; }
    public void setExtra(String extra) { this.extra = extra; }
}
