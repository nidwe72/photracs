package photracs.model;

import jakarta.persistence.*;

/**
 * A lens hood by its code, e.g. HN-1 (lenses.md L18.14; phase B3, V0051). A built-in hood is
 * not a code: it is text in the version note (XF P4, VNO).
 */
@Entity
@Table(name = "LENS_HOOD",
        indexes = {
                @Index(name = "uk_lens_hood_code", columnList = "code", unique = true)})
public class LensHood {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "code", nullable = false)
    private String code;

    @Column(name = "note", length = 1000)
    private String note;


    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getCode() { return code; }
    public void setCode(String code) { this.code = code; }

    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }
}
