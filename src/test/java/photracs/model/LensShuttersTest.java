package photracs.model;

import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Shutters, phase A4a of the lens model update (migration V0036; lenses.md
 * L18.8, L18.19; decisions SH, US, SR, USP): the company "unknown" with the
 * shutter-producer role owns the shutter "unknown" with the size "unknown",
 * and every lens on the mount Shutter has an option; phase B4 (V0053): the
 * export's shutters, sizes and options in place of the unknown one.
 */
@SpringBootTest
@Transactional
class LensShuttersTest {

    @Autowired EntityManager em;

    private long count(String jpql) {
        return em.createQuery(jpql, Long.class).getSingleResult();
    }

    @Test
    void theUnknownShutterBelongsToTheCompanyUnknown() {
        CameraLensShutterSize size = em.createQuery(
                "select z from CameraLensShutterSize z where z.sourceKey = 'shutter:unknown:unknown'",
                CameraLensShutterSize.class).getSingleResult();
        assertEquals("unknown", size.getSize());
        assertNull(size.getCellThread());
        CameraLensShutter shutter = size.getShutter();
        assertEquals("unknown", shutter.getName());
        assertEquals("shutter:unknown", shutter.getSourceKey());
        assertNull(shutter.getFromYear());
        PhotoEquipmentCompany company = shutter.getProducer().getCompany();
        assertEquals("unknown", company.getName());
        assertEquals("maker:unknown", company.getSourceKey());
        assertNull(shutter.getProducer().getFromYear());
        assertEquals(List.of("unknown"), em.createQuery(
                "select n.name from CompanyName n where n.company = :c", String.class)
                .setParameter("c", company).getResultList());
        assertEquals(1, count("select count(z) from CameraLensShutterSize z where z.shutter.sourceKey = 'shutter:unknown'"));
    }

    @Test
    void theExportShuttersAndTheirProducers() {
        // B4 (V0053): six shutters of shutters.yaml, every one with a size "unknown"
        assertEquals(List.of("Compound", "Compur", "Copal", "Ibso", "Prontor-S", "Synchro-Compur", "unknown"),
                em.createQuery("select s.name from CameraLensShutter s order by s.name", String.class).getResultList());
        assertEquals(List.of("Copal", "Friedrich Deckel", "Alfred Gauthier", "unknown").stream().sorted().toList(),
                em.createQuery("select p.company.name from CameraLensShutterProducer p order by p.company.name",
                        String.class).getResultList());
        assertEquals(26, count("select count(z) from CameraLensShutterSize z"));
        assertEquals(7, count("select count(z) from CameraLensShutterSize z where z.size = 'unknown'"));
        CameraLensShutterSize copal3 = em.createQuery(
                "select z from CameraLensShutterSize z where z.sourceKey = 'shutter:copal:3'",
                CameraLensShutterSize.class).getSingleResult();
        assertEquals("3", copal3.getSize());
        assertEquals("M62×0.75", copal3.getCellThread());
        CameraLensShutter compound = em.createQuery(
                "select s from CameraLensShutter s where s.sourceKey = 'shutter:compound'", CameraLensShutter.class)
                .getSingleResult();
        assertEquals(1902, compound.getFromYear());
        assertEquals("maker:deckel", compound.getProducer().getCompany().getSourceKey());
    }

    @Test
    void everyShutterLensHasItsOptions() {
        // 625 of A4a (V0036) + 201 for the new Shutter lenses of B3 (V0051, decision SO); B4 (V0053) puts
        // the export's options in place of the unknown one: 833 options on the 826 Shutter lenses
        assertEquals(833, count("select count(o) from CameraLensShutterOption o"));
        assertEquals(826, count("select count(l) from CameraLens l where l.mount.sourceKey = 'mount:shutter'"));
        assertEquals(0, count("select count(l) from CameraLens l where l.mount.sourceKey = 'mount:shutter'"
                + " and (select count(o) from CameraLensShutterOption o where o.lens = l) = 0"));
        assertEquals(0, count("select count(o) from CameraLensShutterOption o where o.lens.mount.kind <> CameraLensMountKind.SHUTTER"));
        assertEquals(99, count("select count(distinct o.lens) from CameraLensShutterOption o"
                + " where o.size.sourceKey <> 'shutter:unknown:unknown'"));
        assertEquals(614, count("select count(o) from CameraLensShutterOption o where o.size.sourceKey = 'shutter:unknown:unknown'"
                + " and o.certainty = Certainty.UNKNOWN"));
        assertEquals(117, count("select count(o) from CameraLensShutterOption o where o.size.sourceKey = 'shutter:unknown:unknown'"
                + " and o.certainty = Certainty.PROBABLE"));
        // the Color-Heliar 105 mm f/3.5: Synchro-Compur 0, or another shutter (the export's order)
        assertEquals(List.of("shutter:synchro-compur:0", "shutter:unknown:unknown"), em.createQuery(
                "select o.size.sourceKey from CameraLensShutterOption o where o.lens.id = 2061 order by o.id",
                String.class).getResultList());
    }

    @Test
    void anOptionRoundTrips() {
        CameraLens lens = em.createQuery("select l from CameraLens l where l.mount.sourceKey = 'mount:shutter'",
                CameraLens.class).setMaxResults(1).getSingleResult();
        PhotoEquipmentCompany company = new PhotoEquipmentCompany();
        company.setName("Test Verschluss");
        company.setSourceKey("maker:test-verschluss");
        em.persist(company);
        CameraLensShutterProducer producer = new CameraLensShutterProducer();
        producer.setCompany(company);
        producer.setFromYear(1912);
        em.persist(producer);
        CameraLensShutter shutter = new CameraLensShutter();
        shutter.setProducer(producer);
        shutter.setName("Testur");
        shutter.setFromYear(1912);
        shutter.setToYear(1950);
        shutter.setSourceKey("shutter:testur");
        em.persist(shutter);
        CameraLensShutterSize size = new CameraLensShutterSize();
        size.setShutter(shutter);
        size.setSize("00");
        size.setCellThread("M22.5x0.5");
        size.setSourceKey("shutter:testur:00");
        em.persist(size);
        CameraLensShutterOption option = new CameraLensShutterOption();
        option.setLens(lens);
        option.setSize(size);
        option.setFromYear(1930);
        em.persist(option);
        em.flush();
        em.clear();

        CameraLensShutterOption back = em.find(CameraLensShutterOption.class, option.getId());
        assertEquals(Certainty.UNKNOWN, back.getCertainty(), "default");
        assertEquals(1930, back.getFromYear());
        assertNull(back.getToYear());
        assertEquals(lens.getId(), back.getLens().getId());
        assertEquals("00", back.getSize().getSize());
        assertEquals("M22.5x0.5", back.getSize().getCellThread());
        assertEquals("Testur", back.getSize().getShutter().getName());
        assertEquals(1950, back.getSize().getShutter().getToYear());
        assertEquals("Test Verschluss", back.getSize().getShutter().getProducer().getCompany().getName());
        assertEquals(1912, back.getSize().getShutter().getProducer().getFromYear());
        assertEquals("UNKNOWN", em.createNativeQuery(
                "select certainty from camera_lens_shutter_option where id = " + option.getId()).getSingleResult());
    }
}
