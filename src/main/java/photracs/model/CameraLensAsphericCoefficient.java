package photracs.model;

import jakarta.persistence.*;

/**
 * An aspheric coefficient of a surface, e.g. A4 = 1.644e-05 (lenses.md L18.10; decision LS; phase B9,
 * V0059).
 */
@Entity
@Table(name = "CAMERA_LENS_ASPHERIC_COEFFICIENT",
        indexes = {@Index(name = "uk_camera_lens_aspheric_coefficient", columnList = "surface_id,power", unique = true)})
public class CameraLensAsphericCoefficient {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "surface_id", nullable = false)
    private CameraLensSurface surface;

    /** The power of the term: 4 for A4 and so on. */
    @Column(name = "power", nullable = false)
    private Integer power;

    @Column(name = "coefficient", nullable = false)
    private Double coefficient;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensSurface getSurface() { return surface; }
    public void setSurface(CameraLensSurface surface) { this.surface = surface; }

    public Integer getPower() { return power; }
    public void setPower(Integer power) { this.power = power; }

    public Double getCoefficient() { return coefficient; }
    public void setCoefficient(Double coefficient) { this.coefficient = coefficient; }
}
