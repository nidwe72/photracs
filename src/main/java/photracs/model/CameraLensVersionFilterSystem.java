package photracs.model;

import jakarta.persistence.*;

/**
 * A filter system of a version (lenses.md L18.14, decision VT: the filter is a list on the
 * version; phase B3, V0051). Named join entity: the code has no {@code @ManyToMany}.
 */
@Entity
@Table(name = "CAMERA_LENS_VERSION_FILTER_SYSTEM",
        indexes = {
                @Index(name = "uk_camera_lens_version_filter_system", columnList = "version_id,filter_system_id", unique = true),
                @Index(name = "idx_camera_lens_version_filter_system_filter", columnList = "filter_system_id")})
public class CameraLensVersionFilterSystem {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "version_id", nullable = false)
    private CameraLensVersion version;

    @ManyToOne(optional = false)
    @JoinColumn(name = "filter_system_id", nullable = false)
    private FilterSystem filterSystem;


    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensVersion getVersion() { return version; }
    public void setVersion(CameraLensVersion version) { this.version = version; }

    public FilterSystem getFilterSystem() { return filterSystem; }
    public void setFilterSystem(FilterSystem filterSystem) { this.filterSystem = filterSystem; }
}
