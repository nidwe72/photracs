package photracs.model;

import jakarta.persistence.*;

/**
 * An optical construction, shared by many models (lenses.md L18.10; decisions LS, SG, EG, NH; phase B8,
 * V0056). It is the only home of the element and group counts (NH, V0058 dropped them from the model);
 * a model links to it by {@link CameraLensModelConstruction}. A bare construction holds only counts
 * (EG, key {@code construction:bare:<catalogue id>}).
 */
@Entity
@Table(name = "CAMERA_LENS_CONSTRUCTION",
        indexes = {
                @Index(name = "uk_camera_lens_construction_source_key", columnList = "source_key", unique = true),
                @Index(name = "idx_camera_lens_construction_type", columnList = "type_id")})
public class CameraLensConstruction {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /** The design id for imported ones (decision CN), e.g. {@code us4908639a}. */
    @Column(name = "name", nullable = false)
    private String name;

    /** Number of lens elements. */
    @Column(name = "element_count")
    private Integer elementCount;

    /** Number of groups. */
    @Column(name = "group_count")
    private Integer groupCount;

    @ManyToOne
    @JoinColumn(name = "type_id")
    private CameraLensConstructionType type;

    /** How sure the type is; UNKNOWN by default. */
    @Enumerated(EnumType.STRING)
    @Column(name = "type_certainty", nullable = false)
    private Certainty typeCertainty = Certainty.UNKNOWN;

    /** The designer as the source names him (decision MD: person text for now, DSG). */
    @Column(name = "designer")
    private String designer;

    @Column(name = "note", length = 1000)
    private String note;

    /** {@code construction:<design id>} (L18.18). */
    @Column(name = "source_key")
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public Integer getElementCount() { return elementCount; }
    public void setElementCount(Integer elementCount) { this.elementCount = elementCount; }

    public Integer getGroupCount() { return groupCount; }
    public void setGroupCount(Integer groupCount) { this.groupCount = groupCount; }

    public CameraLensConstructionType getType() { return type; }
    public void setType(CameraLensConstructionType type) { this.type = type; }

    public Certainty getTypeCertainty() { return typeCertainty; }
    public void setTypeCertainty(Certainty typeCertainty) { this.typeCertainty = typeCertainty; }

    public String getDesigner() { return designer; }
    public void setDesigner(String designer) { this.designer = designer; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
