package photracs.model;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;

public interface CameraProducerRepository extends JpaRepository<CameraProducer, Long> {
    /** The producer whose company came from this source maker, e.g. {@code maker:nikon} (lenses.md L3.1). */
    Optional<CameraProducer> findByCompanySourceKey(String sourceKey);
}
