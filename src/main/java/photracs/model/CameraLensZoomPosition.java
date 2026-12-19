package photracs.model;

import jakarta.persistence.*;

/**
 * One zoom position of a construction's lens setup (lenses.md L18.10; decision LS; phase B9, V0059):
 * focal length, back focus and f-number in that position; its variable gaps are
 * {@link CameraLensZoomGap}.
 */
@Entity
@Table(name = "CAMERA_LENS_ZOOM_POSITION",
        indexes = {@Index(name = "uk_camera_lens_zoom_position", columnList = "construction_id,position", unique = true)})
public class CameraLensZoomPosition {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "construction_id", nullable = false)
    private CameraLensConstruction construction;

    /** 1 = the first position in the patent. */
    @Column(name = "position", nullable = false)
    private Integer position;

    @Column(name = "focal")
    private Double focal;

    @Column(name = "back_focus")
    private Double backFocus;

    @Column(name = "f_number")
    private Double fNumber;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensConstruction getConstruction() { return construction; }
    public void setConstruction(CameraLensConstruction construction) { this.construction = construction; }

    public Integer getPosition() { return position; }
    public void setPosition(Integer position) { this.position = position; }

    public Double getFocal() { return focal; }
    public void setFocal(Double focal) { this.focal = focal; }

    public Double getBackFocus() { return backFocus; }
    public void setBackFocus(Double backFocus) { this.backFocus = backFocus; }

    public Double getFNumber() { return fNumber; }
    public void setFNumber(Double fNumber) { this.fNumber = fNumber; }
}
