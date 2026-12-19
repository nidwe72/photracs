package photracs.model;

import jakarta.persistence.*;

/**
 * One source key an import changed or retired (lenses.md L18.32, decision
 * RP; V0039): the record keeps its id and only its current key in
 * {@code source_key}; the old knowhowAi key is looked up here by a later
 * import. {@code newKey} is empty when the key was retired (a model deleted
 * by a merge, MV). Written by the export importer ({@code tools/importer}),
 * not on any form.
 */
@Entity
@Table(name = "SOURCE_KEY_HISTORY",
        indexes = {
                @Index(name = "idx_source_key_history_old_key", columnList = "old_key"),
                @Index(name = "idx_source_key_history_record", columnList = "record_type,record_id")})
public class SourceKeyHistory {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Enumerated(EnumType.STRING)
    @Column(name = "record_type", nullable = false)
    private SourceKeyRecordType recordType;

    /** Id of the lens, version or model (no foreign key: one column for three tables). */
    @Column(name = "record_id", nullable = false)
    private Long recordId;

    @Column(name = "old_key", nullable = false, length = 1000)
    private String oldKey;

    @Column(name = "new_key", length = 1000)
    private String newKey;

    /** The import phase, e.g. {@code B3}. */
    @Column(name = "phase", nullable = false)
    private String phase;

    /** UTC, {@code yyyy-MM-dd HH:mm:ss}. */
    @Column(name = "changed_at")
    private String changedAt;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public SourceKeyRecordType getRecordType() { return recordType; }
    public void setRecordType(SourceKeyRecordType recordType) { this.recordType = recordType; }

    public Long getRecordId() { return recordId; }
    public void setRecordId(Long recordId) { this.recordId = recordId; }

    public String getOldKey() { return oldKey; }
    public void setOldKey(String oldKey) { this.oldKey = oldKey; }

    public String getNewKey() { return newKey; }
    public void setNewKey(String newKey) { this.newKey = newKey; }

    public String getPhase() { return phase; }
    public void setPhase(String phase) { this.phase = phase; }

    public String getChangedAt() { return changedAt; }
    public void setChangedAt(String changedAt) { this.changedAt = changedAt; }
}
