package photracs.model;

import jakarta.persistence.*;

/**
 * How a lens focuses, e.g. "Stepping motor" (lenses.md L18.14, L18.33 decision RL; phase B3,
 * V0051): one row per kind.
 */
@Entity
@Table(name = "FOCUS_DRIVE",
        indexes = {
                @Index(name = "uk_focus_drive_name", columnList = "name", unique = true)})
public class FocusDrive {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "name", nullable = false)
    private String name;

    @Column(name = "note", length = 1000)
    private String note;


    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }
}
