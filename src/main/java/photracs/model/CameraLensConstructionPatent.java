package photracs.model;

import jakarta.persistence.*;

/**
 * A patent of a construction with the example number in the patent (lenses.md L18.10; decisions MD,
 * MP, NM; phase B8, V0056), e.g. the Cooke triplet with GB 22607/1893 and US 540,122.
 */
@Entity
@Table(name = "CAMERA_LENS_CONSTRUCTION_PATENT",
        indexes = {
                @Index(name = "idx_camera_lens_construction_patent_construction", columnList = "construction_id"),
                @Index(name = "idx_camera_lens_construction_patent_patent", columnList = "patent_id")})
public class CameraLensConstructionPatent {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "construction_id", nullable = false)
    private CameraLensConstruction construction;

    @ManyToOne(optional = false)
    @JoinColumn(name = "patent_id", nullable = false)
    private Patent patent;

    /** The example in the patent, e.g. "2" or "Fig. 9". */
    @Column(name = "example_number")
    private String exampleNumber;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensConstruction getConstruction() { return construction; }
    public void setConstruction(CameraLensConstruction construction) { this.construction = construction; }

    public Patent getPatent() { return patent; }
    public void setPatent(Patent patent) { this.patent = patent; }

    public String getExampleNumber() { return exampleNumber; }
    public void setExampleNumber(String exampleNumber) { this.exampleNumber = exampleNumber; }
}
