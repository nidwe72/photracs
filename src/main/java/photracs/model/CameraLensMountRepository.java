package photracs.model;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;

public interface CameraLensMountRepository extends JpaRepository<CameraLensMount, Long> {
    Optional<CameraLensMount> findByName(String name);

    /** The mount from this source mount, e.g. {@code mount:nikon-f} (lenses.md L3.1). */
    Optional<CameraLensMount> findBySourceKey(String sourceKey);
}
