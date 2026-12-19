package photracs.model;

import jakarta.persistence.*;

/**
 * A filter system: kind and size, e.g. "Screw-in 52 mm" (lenses.md L18.14, decisions VT, RL;
 * phase B3, V0051). A version has a list of them ({@link CameraLensVersionFilterSystem}).
 */
@Entity
@Table(name = "FILTER_SYSTEM",
        indexes = {
                @Index(name = "uk_filter_system_name", columnList = "name", unique = true)})
public class FilterSystem {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Enumerated(EnumType.STRING)
    @Column(name = "kind", nullable = false)
    private FilterSystemKind kind;

    /** In mm; for SERIES the Series number; empty when not given (e.g. drop-in). */
    @Column(name = "size")
    private Double size;

    /** The caption, unique, e.g. "Screw-in 52 mm", "Series 7". */
    @Column(name = "name", nullable = false)
    private String name;


    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public FilterSystemKind getKind() { return kind; }
    public void setKind(FilterSystemKind kind) { this.kind = kind; }

    public Double getSize() { return size; }
    public void setSize(Double size) { this.size = size; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }
}
