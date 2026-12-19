package photracs.model;

import jakarta.persistence.*;

/**
 * Which camera mount an adapter system fits, with years (lenses.md L18.6,
 * decision LM; phase B2, V0045). A lens keeps its mount = the adapter
 * system (e.g. T2); this row links the system to a camera mount. No source
 * has adapter data, so the rows are entered on the mount form.
 */
@Entity
@Table(name = "CAMERA_LENS_ADAPTER",
        uniqueConstraints = @UniqueConstraint(name = "uk_camera_lens_adapter",
                columnNames = {"system_id", "camera_mount_id"}),
        indexes = @Index(name = "idx_camera_lens_adapter_camera_mount", columnList = "camera_mount_id"))
public class CameraLensAdapter {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /** The adapter system (a mount of kind ADAPTER_SYSTEM). */
    @ManyToOne(optional = false)
    @JoinColumn(name = "system_id", nullable = false)
    private CameraLensMount system;

    @ManyToOne(optional = false)
    @JoinColumn(name = "camera_mount_id", nullable = false)
    private CameraLensMount cameraMount;

    @Column(name = "from_year")
    private Integer fromYear;

    @Column(name = "to_year")
    private Integer toYear;

    @Column(name = "note", length = 1000)
    private String note;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensMount getSystem() { return system; }
    public void setSystem(CameraLensMount system) { this.system = system; }

    public CameraLensMount getCameraMount() { return cameraMount; }
    public void setCameraMount(CameraLensMount cameraMount) { this.cameraMount = cameraMount; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }
}
