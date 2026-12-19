package photracs.model;

import jakarta.persistence.*;

/**
 * A variable gap of a zoom position: the distance after a surface in that position (lenses.md L18.10;
 * decision LS; phase B9, V0059).
 */
@Entity
@Table(name = "CAMERA_LENS_ZOOM_GAP",
        indexes = {@Index(name = "uk_camera_lens_zoom_gap", columnList = "zoom_position_id,surface_index", unique = true)})
public class CameraLensZoomGap {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "zoom_position_id", nullable = false)
    private CameraLensZoomPosition zoomPosition;

    /** The gap after this surface (its {@link CameraLensSurface#getSurfaceIndex() index}). */
    @Column(name = "surface_index", nullable = false)
    private Integer surfaceIndex;

    @Column(name = "distance", nullable = false)
    private Double distance;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensZoomPosition getZoomPosition() { return zoomPosition; }
    public void setZoomPosition(CameraLensZoomPosition zoomPosition) { this.zoomPosition = zoomPosition; }

    public Integer getSurfaceIndex() { return surfaceIndex; }
    public void setSurfaceIndex(Integer surfaceIndex) { this.surfaceIndex = surfaceIndex; }

    public Double getDistance() { return distance; }
    public void setDistance(Double distance) { this.distance = distance; }
}
