package photracs.model;

/**
 * Kind of a relation between two companies (lenses.md L18.9, L18.18;
 * decisions MB, RK; phase B6, V0049). Licences are no company relation: a
 * brand licence is a {@link BrandOwnership}, a design licence a model
 * relation. Rare source kinds (training, family tie ...) are lines of the
 * company's note instead (RK, NH).
 */
public enum CompanyRelationKind {
    /** One company took over the other or a part of it; the note says who. */
    TAKEOVER,
    /** The two merged. */
    MERGER,
    /** One became the other under a new name. */
    RENAME,
    /** One built or supplied something for the other. */
    CONTRACT,
    /** One sold the other's products. */
    DISTRIBUTION,
    /** One was split off from the other. */
    SPIN_OFF,
    /** They worked together. */
    PARTNER
}
