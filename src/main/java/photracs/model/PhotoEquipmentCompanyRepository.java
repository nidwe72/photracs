package photracs.model;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;

public interface PhotoEquipmentCompanyRepository extends JpaRepository<PhotoEquipmentCompany, Long> {

    /** The company from this source maker, e.g. {@code maker:agilux} (lenses.md L3.1). */
    Optional<PhotoEquipmentCompany> findBySourceKey(String sourceKey);
}
