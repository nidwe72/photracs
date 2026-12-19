package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * "+" switch on list views (`viewIntegration.md` V5): a ViewNodeAllowAdd
 * row "false" hides "+", no row means true (V0002 sets it on the
 * filtered camera views).
 */
@SpringBootTest
class ViewNodeAllowAddTest {

    @Autowired AppConfigStore store;

    private ViewNode view(String code) {
        return find(store.getAppConfig().getViewTree(), code);
    }

    private static ViewNode find(Map<String, ViewNode> nodes, String code) {
        for (ViewNode n : nodes.values()) {
            if (code.equals(n.getCode())) return n;
            for (ViewNode c : n.getChildren()) {
                ViewNode hit = find(Map.of(c.getCode(), c), code);
                if (hit != null) return hit;
            }
        }
        return null;
    }

    @Test
    void filteredViewsHideAddOthersKeepIt() {
        for (String code : new String[]{"Nikon", "Minolta", "chinonCameras"}) {
            assertFalse(view(code).isAllowAdd(), code);
            assertNotNull(view(code).getAllowAddNodeId(), code);
        }
        assertTrue(view("cameras").isAllowAdd());
        assertNull(view("cameras").getAllowAddNodeId(), "no row: default true");
    }
}
