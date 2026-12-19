package photracs.model;

import jakarta.persistence.*;

/**
 * A dated small change of a lens: coating, finish or edition (lenses.md L18.5, decision VA;
 * phase B3, V0051).
 */
@Entity
@Table(name = "CAMERA_LENS_NOTE",
        indexes = {
                @Index(name = "idx_camera_lens_note_lens", columnList = "lens_id")})
public class CameraLensNote {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "lens_id", nullable = false)
    private CameraLens lens;

    @Enumerated(EnumType.STRING)
    @Column(name = "kind", nullable = false)
    private CameraLensNoteKind kind;

    @Column(name = "from_year")
    private Integer fromYear;

    @Column(name = "to_year")
    private Integer toYear;

    @Column(name = "text", nullable = false, length = 1000)
    private String text;


    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLens getLens() { return lens; }
    public void setLens(CameraLens lens) { this.lens = lens; }

    public CameraLensNoteKind getKind() { return kind; }
    public void setKind(CameraLensNoteKind kind) { this.kind = kind; }

    public Integer getFromYear() { return fromYear; }
    public void setFromYear(Integer fromYear) { this.fromYear = fromYear; }

    public Integer getToYear() { return toYear; }
    public void setToYear(Integer toYear) { this.toYear = toYear; }

    public String getText() { return text; }
    public void setText(String text) { this.text = text; }
}
