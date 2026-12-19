package photracs.model;

import jakarta.persistence.*;

/**
 * A lens model in a lens line (lenses.md L18.11; decision LM: stored membership; phase B10, V0061); the join
 * entity of line and model, as the code has no {@code @ManyToMany}.
 */
@Entity
@Table(name = "CAMERA_LENS_LINE_MEMBER",
        indexes = {
                @Index(name = "uk_camera_lens_line_member", columnList = "line_id,model_id", unique = true),
                @Index(name = "idx_camera_lens_line_member_model", columnList = "model_id")})
public class CameraLensLineMember {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    @JoinColumn(name = "line_id", nullable = false)
    private CameraLensLine line;

    @ManyToOne(optional = false)
    @JoinColumn(name = "model_id", nullable = false)
    private CameraLensModel model;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public CameraLensLine getLine() { return line; }
    public void setLine(CameraLensLine line) { this.line = line; }

    public CameraLensModel getModel() { return model; }
    public void setModel(CameraLensModel model) { this.model = model; }
}
