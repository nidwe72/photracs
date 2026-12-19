package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.support.TransactionTemplate;
import sciens.cyrodracs.appconfig.AppConfigStore;
import sciens.cyrodracs.appconfig.DataForm;
import sciens.cyrodracs.appconfig.DataFormData;
import sciens.cyrodracs.appconfig.DataFormElement;
import sciens.cyrodracs.appconfig.DataFormElementType;
import sciens.cyrodracs.appconfig.ParentLink;
import sciens.cyrodracs.appconfig.TableColumn;
import sciens.cyrodracs.appconfig.service.DataFormSaveService;
import sciens.cyrodracs.appconfig.service.GridDataService;
import sciens.cyrodracs.appconfig.service.ViewDataService;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Companies, company relations, brands and builders (lens model update,
 * phase B6; lenses.md L18.9, L18.19 B6; decisions WM, MB, RK, PB, BR, NH).
 * V0049 imported them from {@code companies.yaml}, {@code brands.yaml} and
 * {@code lens_model.yaml} of the full export; V0050 shows them on the
 * company, brand and model forms and adds the Brands list.
 */
@SpringBootTest
class LensCompaniesAndBrandsTest {

    static final String VIVITAR = "maker:vivitar";
    static final String NOKTON = "lens:cv-nokton-50mm-f1.5-1999";

    @Autowired AppConfigStore store;
    @Autowired DataFormSaveService saveService;
    @Autowired GridDataService grids;
    @Autowired ViewDataService viewData;
    @Autowired EntityManager em;
    @Autowired TransactionTemplate tx;

    private final List<Runnable> undo = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (int i = undo.size() - 1; i >= 0; i--) undo.get(i).run();
        undo.clear();
    }

    private long count(String jpql) {
        return tx.execute(s -> em.createQuery(jpql, Long.class).getSingleResult());
    }

    private long id(String entity, String key) {
        return tx.execute(s -> em.createQuery("select x.id from " + entity + " x where x.sourceKey = :k", Long.class)
                .setParameter("k", key).getSingleResult());
    }

    private DataForm form(String code) {
        return store.getAppConfig().getDataForms().get(code);
    }

    private static List<String> headers(DataFormElement grid) {
        return grid.getTableColumns().stream().map(TableColumn::getHeader).toList();
    }

    // ── the data of V0049 ─────────────────────────────────────────

    @Test
    void theNewCompaniesArrivedWithTheirNameHistory() {
        assertEquals(454, count("select count(c) from PhotoEquipmentCompany c"), "+ 5 of the export v2 (B6b, V0054)");
        assertEquals(867, count("select count(n) from CompanyName n"));
        assertEquals(0, count("select count(c) from PhotoEquipmentCompany c where c.sourceKey is null and c.id > 326"));
        tx.executeWithoutResult(s -> {
            PhotoEquipmentCompany adox = em.find(PhotoEquipmentCompany.class, id("PhotoEquipmentCompany", "maker:adox"));
            assertEquals("Dr. C. Schleussner Fotowerke", adox.getName(), "the export name without the brackets (L16)");
            assertEquals("Dr. C. Schleussner Fotowerke (Adox)", adox.getFullName());
            assertEquals(1860, adox.getFoundedYear());
            assertNull(adox.getClosedYear());
            assertEquals(3L, em.createQuery("select count(n) from CompanyName n where n.company = :c", Long.class)
                    .setParameter("c", adox).getSingleResult());
            PhotoEquipmentCompany polaroid = em.find(PhotoEquipmentCompany.class,
                    id("PhotoEquipmentCompany", "maker:polaroid"));
            assertEquals(325L, polaroid.getId(), "marked new in the export, but photracs had it: not made twice");
        });
    }

    @Test
    void theCompanyRelationsAndTheRareKindsArrived() {
        // B6b (V0054, export v2): + 6 rebadging CONTRACTs, - 5 relations v1 held from both sides
        assertEquals(313, count("select count(r) from CompanyRelation r"));
        assertEquals(138, count("select count(r) from CompanyRelation r where r.kind = photracs.model.CompanyRelationKind.CONTRACT"));
        assertEquals(58, count("select count(r) from CompanyRelation r where r.kind = photracs.model.CompanyRelationKind.TAKEOVER"));
        assertEquals(11, count("select count(r) from CompanyRelation r where r.kind = photracs.model.CompanyRelationKind.SPIN_OFF"));
        assertEquals(0, count("select count(r) from CompanyRelation r where r.company = r.otherCompany"));
        assertEquals(43, count("select count(c) from PhotoEquipmentCompany c where c.note is not null"));
        tx.executeWithoutResult(s -> {
            // turned round by the export v2 (B6b, V0054): the buyer acts
            CompanyRelation hanimex = em.createQuery("select r from CompanyRelation r where r.otherCompany.sourceKey = :k "
                    + "and r.company.sourceKey = 'maker:hanimex'", CompanyRelation.class)
                    .setParameter("k", VIVITAR).getSingleResult();
            assertEquals(CompanyRelationKind.TAKEOVER, hanimex.getKind());
            assertTrue(hanimex.getDirected());
            assertEquals(1985, hanimex.getFromYear());
            assertEquals(Certainty.PROBABLE, hanimex.getCertainty());
            assertEquals("Hanimex Group buys Vivitar", hanimex.getNote());
            String aldis = em.createQuery("select c.note from PhotoEquipmentCompany c where c.sourceKey = 'maker:aldis'",
                    String.class).getSingleResult();
            assertEquals("H. L. Aldis previously lens designer at Dallmeyer (Stigmatic) (training, Dallmeyer, 1901)", aldis);
        });
    }

    @Test
    void theRelationsHaveTheirDirection() {
        // B6b (V0054, export v2): the company acts on the other company for these kinds, none for MERGER / PARTNER
        assertEquals(223, count("select count(r) from CompanyRelation r where r.directed = true"));
        assertEquals(0, count("select count(r) from CompanyRelation r where r.directed = true and r.kind in "
                + "(photracs.model.CompanyRelationKind.MERGER, photracs.model.CompanyRelationKind.PARTNER)"));
        assertEquals(0, count("select count(r) from CompanyRelation r where r.directed = false and r.kind not in "
                + "(photracs.model.CompanyRelationKind.MERGER, photracs.model.CompanyRelationKind.PARTNER)"));
        // the rebadging relations, client -> builder
        assertEquals(1, count("select count(r) from CompanyRelation r where r.company.sourceKey = 'maker:wittnauer' "
                + "and r.otherCompany.sourceKey = 'maker:braun' and r.directed = true"));
        assertEquals(2, count("select count(r) from CompanyRelation r where r.company.sourceKey = 'maker:kmart' "
                + "and r.otherCompany.sourceKey in ('maker:ricoh', 'maker:petri') and r.directed = true"));
        // v1 held Rollei / Voigtländer from both sides: one relation, Rollei takes over Voigtländer
        assertEquals(1, count("select count(r) from CompanyRelation r where r.kind = "
                + "photracs.model.CompanyRelationKind.TAKEOVER and r.fromYear = 1972 and "
                + "'maker:voigtlaender' in (r.company.sourceKey, r.otherCompany.sourceKey)"));
        assertEquals(1, count("select count(c) from PhotoEquipmentCompany c where c.sourceKey = 'maker:emil-busch'"),
                "no record in the export v2, kept");
    }

    @Test
    void theFiveBrandsWithTheirOwnersAndLicensees() {
        assertEquals(5, count("select count(b) from Brand b"), "Voigtländer (B6) + Contax, Kodak, Miranda, Rollei (B6b)");
        assertEquals(10, count("select count(o) from BrandOwnership o"));
        tx.executeWithoutResult(s -> {
            Brand contax = em.find(Brand.class, id("Brand", "brand:contax"));
            List<BrandOwnership> owners = em.createQuery("select o from BrandOwnership o where o.brand = :b "
                    + "order by o.id", BrandOwnership.class).setParameter("b", contax).getResultList();
            assertEquals(List.of("maker:carl-zeiss-oberkochen", "maker:yashica"),
                    owners.stream().map(o -> o.getCompany().getSourceKey()).toList());
            assertEquals(List.of(BrandOwnershipKind.OWNER, BrandOwnershipKind.LICENCE),
                    owners.stream().map(BrandOwnership::getKind).toList());
            assertEquals(1983, owners.get(1).getToYear());
            Brand miranda = em.find(Brand.class, id("Brand", "brand:miranda"));
            assertTrue(miranda.getNote().contains("Cosina"), miranda.getNote());
        });
    }

    @Test
    void voigtlaenderIsABrandAndTheTradeBrandsStayCompanies() {
        assertEquals(0, count("select count(m) from CameraLensModel m where m.soldUnder is not null"));
        tx.executeWithoutResult(s -> {
            Brand b = em.find(Brand.class, id("Brand", "brand:voigtlaender"));
            assertEquals("Voigtländer", b.getName());
            List<BrandOwnership> owners = em.createQuery("select o from BrandOwnership o where o.brand = :b "
                    + "order by o.fromYear", BrandOwnership.class).setParameter("b", b).getResultList();
            assertEquals(List.of("maker:voigtlaender", "maker:rollei", "maker:cosina"),
                    owners.stream().map(o -> o.getCompany().getSourceKey()).toList());
            assertEquals(List.of(BrandOwnershipKind.OWNER, BrandOwnershipKind.OWNER, BrandOwnershipKind.LICENCE),
                    owners.stream().map(BrandOwnership::getKind).toList());
            assertEquals(1972, owners.get(1).getFromYear());
            assertEquals(1999, owners.get(1).getToYear());
            assertNull(owners.get(2).getToYear());
        });
        // BR: Vivitar is still a company with its lens-producer role, no brand row
        assertEquals(1, count("select count(p) from CameraLensProducer p where p.company.sourceKey = 'maker:vivitar'"));
    }

    @Test
    void theBuildersArrived() {
        assertEquals(321, count("select count(b) from CameraLensModelBuilder b"));
        assertEquals(52, count("select count(b) from CameraLensModelBuilder b where b.company is null"));
        assertEquals(113, count("select count(b) from CameraLensModelBuilder b where b.company.sourceKey = 'maker:cosina'"));
        tx.executeWithoutResult(s -> {
            CameraLensModelBuilder b = em.createQuery("select b from CameraLensModelBuilder b where b.model.sourceKey = :k",
                    CameraLensModelBuilder.class).setParameter("k", NOKTON).getSingleResult();
            assertEquals("maker:cosina", b.getCompany().getSourceKey());
            assertNull(b.getText(), "a text equal to the company's name is not repeated");
            assertEquals(1999, b.getFromYear());
            assertEquals(Certainty.PROBABLE, b.getCertainty());
            assertEquals("maker:voigtlaender", b.getModel().getProducer().getCompany().getSourceKey(),
                    "Voigtländer is the producer, Cosina the builder (PB)");
            CameraLensModelBuilder korea = em.createQuery("select b from CameraLensModelBuilder b where b.text = 'Korea'",
                    CameraLensModelBuilder.class).getSingleResult();
            assertNull(korea.getCompany());
        });
    }

    // ── the screens of V0050 ──────────────────────────────────────

    @Test
    void theCompanyFormShowsNoteRelationsBothWaysAndBrandOwnerships() {
        Map<String, DataFormElement> e = form("companyForm").getElements();
        assertEquals(DataFormElementType.TEXTAREA, e.get("note").getType());
        assertEquals("company", e.get("relations").getParentReference());
        assertEquals("otherCompany", e.get("relationsTo").getParentReference());
        assertEquals("company", e.get("brandOwnerships").getParentReference());
        assertEquals("companyRelationForm", e.get("relations").getDataFormRef());
        assertEquals("companyRelationForm", e.get("relationsTo").getDataFormRef());
        assertEquals("brandOwnershipForm", e.get("brandOwnerships").getDataFormRef());
        assertEquals(List.of("Kind", "Other company", "Directed", "From", "To", "Certainty", "Note"),
                headers(e.get("relations")), "Directed since B6b (V0055)");
        assertEquals(List.of("Kind", "Company", "Directed", "From", "To", "Certainty", "Note"), headers(e.get("relationsTo")));
        assertEquals(List.of("Brand", "Kind", "From", "To", "Certainty", "Note"), headers(e.get("brandOwnerships")));
        assertEquals(List.of("company", "kind", "otherCompany", "directed", "fromYear", "toYear", "certainty", "note"),
                List.copyOf(form("companyRelationForm").getElements().keySet()));
        assertEquals(DataFormElementType.CHECKBOX, form("companyRelationForm").getElements().get("directed").getType());
        long vivitar = id("PhotoEquipmentCompany", VIVITAR);
        assertEquals(5, grids.getGridData("companyForm", "relations", vivitar, Map.of(), 0, 50).totalCount());
        assertEquals(2, grids.getGridData("companyForm", "relationsTo", vivitar, Map.of(), 0, 50).totalCount());
        long cosina = id("PhotoEquipmentCompany", "maker:cosina");
        assertEquals(1, grids.getGridData("companyForm", "brandOwnerships", cosina, Map.of(), 0, 50).totalCount());
    }

    @Test
    void theBrandsListAndFormShowTheOwnerships() {
        ViewDataService.PagedResult page = viewData.getDataPaged("brands", 0, 50);
        assertEquals(5, page.totalCount(), "Voigtländer + the four of B6b (V0054)");
        assertTrue(page.items().stream().anyMatch(r -> "Voigtländer".equals(r.get("name"))));
        Map<String, DataFormElement> e = form("brandForm").getElements();
        assertEquals(List.of("name", "note", "ownerships"), List.copyOf(e.keySet()));
        assertEquals("brand", e.get("ownerships").getParentReference());
        assertEquals(List.of("Company", "Kind", "From", "To", "Certainty", "Note"), headers(e.get("ownerships")));
        assertEquals(List.of("brand", "company", "kind", "fromYear", "toYear", "certainty", "note"),
                List.copyOf(form("brandOwnershipForm").getElements().keySet()));
        assertEquals(3, grids.getGridData("brandForm", "ownerships", id("Brand", "brand:voigtlaender"), Map.of(), 0, 50)
                .totalCount());
    }

    @Test
    void theModelFormShowsSoldUnderAndTheBuilders() {
        Map<String, DataFormElement> e = form("lensModelForm").getElements();
        assertEquals(DataFormElementType.ENTITY_SELECT, e.get("soldUnder").getType());
        assertFalse(e.get("soldUnder").isMandatory());
        assertEquals("model", e.get("builders").getParentReference());
        assertEquals("lensModelBuilderForm", e.get("builders").getDataFormRef());
        assertEquals(List.of("Company", "Text", "From", "To", "Certainty", "Note"), headers(e.get("builders")));
        assertEquals(List.of("model", "company", "text", "fromYear", "toYear", "certainty", "note"),
                List.copyOf(form("lensModelBuilderForm").getElements().keySet()));
        assertEquals("modelBuilderCompanyOrTextValid",
                form("lensModelBuilderForm").getElements().get("company").getValidityRule().getExpressionRef());
        assertEquals(1, grids.getGridData("lensModelForm", "builders", id("CameraLensModel", NOKTON), Map.of(), 0, 50)
                .totalCount());
    }

    @Test
    void aRelationABuilderAndAnOwnershipAreSavedAndTheRulesRefuseBadOnes() {
        long vivitar = id("PhotoEquipmentCompany", VIVITAR);
        long cosina = id("PhotoEquipmentCompany", "maker:cosina");

        DataFormData rel = new DataFormData();
        rel.setDataFormCode("companyRelationForm");
        rel.setValues(new LinkedHashMap<>(Map.of("kind", "CONTRACT", "otherCompany", cosina, "directed", true,
                "fromYear", 1980, "certainty", "GUESSED", "note", "test")));
        rel.setParent(new ParentLink("companyForm", "relations", vivitar));
        long relId = saveService.save(rel).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CompanyRelation.class, relId))));
        tx.executeWithoutResult(s -> {
            assertEquals(vivitar, em.find(CompanyRelation.class, relId).getCompany().getId());
            assertTrue(em.find(CompanyRelation.class, relId).getDirected(), "the direction is saved (B6b)");
        });
        assertEquals(6, grids.getGridData("companyForm", "relations", vivitar, Map.of(), 0, 50).totalCount());

        DataFormData self = new DataFormData();
        self.setDataFormCode("companyRelationForm");
        self.setValues(new LinkedHashMap<>(Map.of("kind", "PARTNER", "otherCompany", vivitar, "certainty", "UNKNOWN")));
        self.setParent(new ParentLink("companyForm", "relations", vivitar));
        String message = assertThrows(RuntimeException.class, () -> saveService.save(self)).getMessage();
        assertTrue(message.contains("cannot be related to itself"), message);

        DataFormData late = new DataFormData();
        late.setDataFormCode("companyRelationForm");
        late.setValues(new LinkedHashMap<>(Map.of("kind", "PARTNER", "otherCompany", cosina, "fromYear", 1990,
                "toYear", 1980, "certainty", "UNKNOWN")));
        late.setParent(new ParentLink("companyForm", "relations", vivitar));
        message = assertThrows(RuntimeException.class, () -> saveService.save(late)).getMessage();
        assertTrue(message.contains("Must not be before fromYear."), message);

        long model = id("CameraLensModel", NOKTON);
        DataFormData builder = new DataFormData();
        builder.setDataFormCode("lensModelBuilderForm");
        builder.setValues(new LinkedHashMap<>(Map.of("text", "a test workshop", "certainty", "GUESSED")));
        builder.setParent(new ParentLink("lensModelForm", "builders", model));
        long builderId = saveService.save(builder).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(CameraLensModelBuilder.class, builderId))));
        assertEquals(2, grids.getGridData("lensModelForm", "builders", model, Map.of(), 0, 50).totalCount());

        DataFormData nobody = new DataFormData();
        nobody.setDataFormCode("lensModelBuilderForm");
        nobody.setValues(new LinkedHashMap<>(Map.of("certainty", "UNKNOWN")));
        nobody.setParent(new ParentLink("lensModelForm", "builders", model));
        message = assertThrows(RuntimeException.class, () -> saveService.save(nobody)).getMessage();
        assertTrue(message.contains("Choose the company, or write who built it as text."), message);

        long brand = id("Brand", "brand:voigtlaender");
        DataFormData own = new DataFormData();
        own.setDataFormCode("brandOwnershipForm");
        own.setValues(new LinkedHashMap<>(Map.of("company", vivitar, "kind", "LICENCE", "fromYear", 2030 - 30,
                "certainty", "GUESSED")));
        own.setParent(new ParentLink("brandForm", "ownerships", brand));
        long ownId = saveService.save(own).getEntityId();
        undo.add(() -> tx.executeWithoutResult(s -> em.remove(em.find(BrandOwnership.class, ownId))));
        assertEquals(4, grids.getGridData("brandForm", "ownerships", brand, Map.of(), 0, 50).totalCount());
    }
}
