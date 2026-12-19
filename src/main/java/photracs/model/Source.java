package photracs.model;

import jakarta.persistence.*;

/**
 * A source of facts: a book, a catalogue, a web page … (lenses.md L18.13,
 * decisions ND, SK; built in phase B0 without claims, review 9; V0039).
 * A web source is one {@code Source} per URL with the key {@code url:<URL>};
 * other sources have {@code source:<id>} (L18.18, KS). Filled by the export
 * importer ({@code tools/importer}).
 */
@Entity
@Table(name = "SOURCE",
        indexes = {@Index(name = "uk_source_source_key", columnList = "source_key", unique = true)})
public class Source {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "title", length = 1000)
    private String title;

    @Column(name = "author", length = 1000)
    private String author;

    @Column(name = "link", length = 1000)
    private String link;

    /** Optional: a source of unknown kind stays empty. */
    @Enumerated(EnumType.STRING)
    @Column(name = "kind")
    private SourceKind kind;

    /** {@code url:<URL>} or {@code source:<id>} (L18.18). */
    @Column(name = "source_key", length = 1000)
    private String sourceKey;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getTitle() { return title; }
    public void setTitle(String title) { this.title = title; }

    public String getAuthor() { return author; }
    public void setAuthor(String author) { this.author = author; }

    public String getLink() { return link; }
    public void setLink(String link) { this.link = link; }

    public SourceKind getKind() { return kind; }
    public void setKind(SourceKind kind) { this.kind = kind; }

    public String getSourceKey() { return sourceKey; }
    public void setSourceKey(String sourceKey) { this.sourceKey = sourceKey; }
}
