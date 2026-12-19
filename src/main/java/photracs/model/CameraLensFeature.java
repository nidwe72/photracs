package photracs.model;

import jakarta.persistence.*;

/**
 * A construction feature, e.g. "Aspherical" (lenses.md L18.10, decisions CT, VL; phase B8, V0056):
 * master data with the eight codes of VL, linked to constructions by {@link CameraLensConstructionFeature}.
 */
@Entity
@Table(name = "CAMERA_LENS_FEATURE",
        indexes = {
                @Index(name = "uk_camera_lens_feature_code", columnList = "code", unique = true)})
public class CameraLensFeature {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /** SYMMETRIC, AIR_SPACED, CEMENTED, CONVERTIBLE_SET, SOFT_FOCUS, ASPHERICAL, ED, INTERNAL_FOCUSING (VL). */
    @Column(name = "code", nullable = false)
    private String code;

    @Column(name = "name", nullable = false)
    private String name;

    @Column(name = "note", length = 1000)
    private String note;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getCode() { return code; }
    public void setCode(String code) { this.code = code; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }
}
