package photracs.model;

import jakarta.persistence.*;

/**
 * A feature of a construction (lenses.md L18.10, decision CT; phase B8, V0056). Named join entity:
 * the code has no {@code @ManyToMany}.
 */
@Entity
@Table(name = "CAMERA_LENS_CONSTRUCTION_FEATURE",
        indexes = {
                @Index(name = "uk_camera_lens_construction_feature", columnList = "construction_id,feature_id", unique = true),
                @Index(name = "idx_camera_lens_construction_feature_feature", columnList = "feature_id")})
public class CameraLensConstructionFeature {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "construction_id", nullable = false)
    private CameraLensConstruction construction;

    @ManyToOne(optional = false)
    @JoinColumn(name = "feature_id", nullable = false)
    private CameraLensFeature feature;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensConstruction getConstruction() { return construction; }
    public void setConstruction(CameraLensConstruction construction) { this.construction = construction; }

    public CameraLensFeature getFeature() { return feature; }
    public void setFeature(CameraLensFeature feature) { this.feature = feature; }
}
